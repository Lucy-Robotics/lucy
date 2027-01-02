use std::net::{IpAddr, SocketAddr};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::time::{Duration, Instant};

use str0m::bwe::{Bitrate, BweKind};
use str0m::change::SdpOffer;
use str0m::format::Codec;
use str0m::media::{MediaKind, MediaTime, Mid};
use str0m::net::{Protocol, Receive};
use str0m::rtp::Extension;
use str0m::{Candidate, Event, IceConnectionState, Input, Output, Rtc, RtcConfig};
use tokio::net::UdpSocket;
use tokio::sync::{mpsc, watch};
use tokio::task::JoinSet;

use crate::encoder::VideoEncoder;
use crate::pace::Pace;
use crate::picture::Picture;

pub type Jpeg = Arc<Vec<u8>>;

const START_BPS: u32 = 1_500_000;
const MAX_BPS: u32 = 4_000_000;
const CONNECT_TIMEOUT: Duration = Duration::from_secs(30);
const DATAGRAM: usize = 2000;
const PLAYOUT_DELAY_ID: u8 = 5;
const RESEND_PACKETS: usize = 1024;
const RESEND_AGE: Duration = Duration::from_secs(3);
const RESEND_CAP: Option<f32> = None;

struct Wanted {
    bps: AtomicU32,
    keyframe: AtomicBool,
    sending: AtomicBool,
}

struct Encoded {
    at: Instant,
    data: Vec<u8>,
}

struct Datagram {
    from: SocketAddr,
    to: SocketAddr,
    data: Vec<u8>,
}

pub async fn answer(offer: &str, frames: watch::Receiver<Option<Jpeg>>) -> Result<String, String> {
    let offer = SdpOffer::from_sdp_string(offer).map_err(|e| e.to_string())?;
    let now = Instant::now();
    let mut rtc = RtcConfig::new()
        .clear_codecs()
        .enable_h264(true)
        .set_extension(PLAYOUT_DELAY_ID, Extension::PlayoutDelay)
        .enable_bwe(Some(Bitrate::bps(START_BPS.into())))
        .build(now);
    let sockets = bind_each_address().await?;
    for socket in &sockets {
        let address = socket.local_addr().map_err(|e| e.to_string())?;
        let candidate = Candidate::host(address, "udp").map_err(|e| e.to_string())?;
        rtc.add_local_candidate(candidate);
    }
    let answer = rtc
        .sdp_api()
        .accept_offer(offer)
        .map_err(|e| e.to_string())?;
    let answer = answer.to_sdp_string();
    let wanted = Arc::new(Wanted {
        bps: AtomicU32::new(START_BPS),
        keyframe: AtomicBool::new(false),
        sending: AtomicBool::new(false),
    });
    let (encoded, video) = mpsc::channel(1);
    let encoder_wanted = wanted.clone();
    tokio::task::spawn_blocking(move || encode_newest(frames, &encoder_wanted, &encoded));
    let peer = Peer {
        rtc,
        sockets,
        wanted,
        video_mid: None,
        pace: Pace::new(START_BPS, MAX_BPS),
        connected: false,
        started: now,
    };
    tokio::spawn(async move {
        if let Err(e) = peer.run(video).await {
            eprintln!("lucy-webrtc: a viewer left on an error: {e}");
        }
    });
    Ok(answer)
}

async fn bind_each_address() -> Result<Vec<Arc<UdpSocket>>, String> {
    let interfaces = if_addrs::get_if_addrs().map_err(|e| e.to_string())?;
    let mut sockets = Vec::new();
    for address in interfaces.iter().map(|interface| interface.ip()) {
        let usable = match address {
            IpAddr::V4(v4) => !v4.is_loopback() && !v4.is_link_local(),
            IpAddr::V6(_) => false,
        };
        if usable && let Ok(socket) = UdpSocket::bind((address, 0)).await {
            sockets.push(Arc::new(socket));
        }
    }
    match sockets.is_empty() {
        true => Err("this machine has no network address to stream from".into()),
        false => Ok(sockets),
    }
}

fn encode_newest(
    mut frames: watch::Receiver<Option<Jpeg>>,
    wanted: &Wanted,
    encoded: &mpsc::Sender<Encoded>,
) {
    let runtime = tokio::runtime::Handle::current();
    let mut encoder = VideoEncoder::default();
    let started = Instant::now();
    loop {
        let open = runtime.block_on(async {
            tokio::select! {
                changed = frames.changed() => changed.is_ok(),
                _ = encoded.closed() => false,
            }
        });
        if !open {
            return;
        }
        let newest = frames.borrow_and_update().clone();
        let Some(jpeg) = newest.filter(|_| wanted.sending.load(Ordering::Relaxed)) else {
            continue;
        };
        let at = Instant::now();
        let picture = Picture::from_jpeg(&jpeg);
        let keyframe = wanted.keyframe.swap(false, Ordering::Relaxed);
        let bps = wanted.bps.load(Ordering::Relaxed);
        let data = picture.and_then(|p| encoder.encode(&p, at - started, bps, keyframe));
        match data {
            Ok(data) if data.is_empty() => {}
            Ok(data) => {
                if encoded.blocking_send(Encoded { at, data }).is_err() {
                    return;
                }
            }
            Err(e) => eprintln!("lucy-webrtc: a frame was skipped: {e}"),
        }
    }
}

struct Peer {
    rtc: Rtc,
    sockets: Vec<Arc<UdpSocket>>,
    wanted: Arc<Wanted>,
    video_mid: Option<Mid>,
    pace: Pace,
    connected: bool,
    started: Instant,
}

impl Peer {
    async fn run(mut self, mut video: mpsc::Receiver<Encoded>) -> Result<(), String> {
        let (arrived, mut datagrams) = mpsc::channel(256);
        let mut readers = JoinSet::new();
        for socket in &self.sockets {
            readers.spawn(read_datagrams(socket.clone(), arrived.clone()));
        }
        let desired = Bitrate::bps(MAX_BPS.into());
        self.rtc.bwe().set_bitrate(Bitrate::ZERO, desired);
        while self.rtc.is_alive() {
            let wake = self.drain().await?;
            tokio::select! {
                _ = tokio::time::sleep_until(wake.into()) => self.tick()?,
                Some(datagram) = datagrams.recv() => self.receive(&datagram)?,
                frame = video.recv() => match frame {
                    Some(frame) => self.send(frame)?,
                    None => return Ok(()),
                },
            }
            if !self.connected && self.started.elapsed() > CONNECT_TIMEOUT {
                return Err("the viewer never connected".into());
            }
            self.steer_encoder();
        }
        Ok(())
    }

    async fn drain(&mut self) -> Result<Instant, String> {
        loop {
            match self.rtc.poll_output().map_err(|e| e.to_string())? {
                Output::Timeout(at) => return Ok(at),
                Output::Transmit(packet) => {
                    let from = |s: &&Arc<UdpSocket>| s.local_addr().ok() == Some(packet.source);
                    if let Some(socket) = self.sockets.iter().find(from) {
                        let _ = socket.send_to(&packet.contents, packet.destination).await;
                    }
                }
                Output::Event(event) => self.react(event),
            }
        }
    }

    fn react(&mut self, event: Event) {
        match event {
            Event::Connected => self.connected = true,
            Event::MediaAdded(media) if media.kind == MediaKind::Video => {
                self.video_mid = Some(media.mid);
                self.forget_sent_packets();
            }
            Event::KeyframeRequest(_) => self.wanted.keyframe.store(true, Ordering::Relaxed),
            Event::EgressBitrateEstimate(BweKind::Twcc { estimate, .. }) => {
                let estimate = estimate.as_f64() as u32;
                if self.pace.network_allows(estimate, Instant::now()) {
                    self.forget_sent_packets();
                    self.wanted.keyframe.store(true, Ordering::Relaxed);
                }
            }
            Event::IceConnectionStateChange(IceConnectionState::Disconnected) => {
                self.rtc.disconnect();
            }
            _ => {}
        }
    }

    fn steer_encoder(&self) {
        let now = Instant::now();
        let sending = self.connected && !self.pace.paused(now);
        self.wanted.sending.store(sending, Ordering::Relaxed);
        let bps = self.pace.target_bps(now);
        self.wanted.bps.store(bps, Ordering::Relaxed);
    }

    fn forget_sent_packets(&mut self) {
        let Some(mid) = self.video_mid else { return };
        if let Some(stream) = self.rtc.direct_api().stream_tx_by_mid(mid, None) {
            stream.set_rtx_cache(RESEND_PACKETS, RESEND_AGE, RESEND_CAP);
        }
    }

    fn tick(&mut self) -> Result<(), String> {
        let now = Input::Timeout(Instant::now());
        self.rtc.handle_input(now).map_err(|e| e.to_string())
    }

    fn receive(&mut self, datagram: &Datagram) -> Result<(), String> {
        let Ok(contents) = datagram.data.as_slice().try_into() else {
            return Ok(());
        };
        let received = Receive {
            proto: Protocol::Udp,
            source: datagram.from,
            destination: datagram.to,
            contents,
        };
        let input = Input::Receive(Instant::now(), received);
        match self.rtc.accepts(&input) {
            true => self.rtc.handle_input(input).map_err(|e| e.to_string()),
            false => Ok(()),
        }
    }

    fn send(&mut self, frame: Encoded) -> Result<(), String> {
        let Some(writer) = self.video_mid.and_then(|mid| self.rtc.writer(mid)) else {
            return Ok(());
        };
        let h264 = writer
            .payload_params()
            .find(|params| params.spec().codec == Codec::H264)
            .map(|params| params.pt());
        let Some(pt) = h264 else {
            return Err("the viewer does not read H.264".into());
        };
        let time = MediaTime::from_90khz((frame.at - self.started).as_micros() as u64 * 9 / 100);
        writer
            .playout_delay(MediaTime::ZERO, MediaTime::ZERO)
            .write(pt, frame.at, time, frame.data)
            .map_err(|e| e.to_string())?;
        self.tick()
    }
}

async fn read_datagrams(socket: Arc<UdpSocket>, arrived: mpsc::Sender<Datagram>) {
    let Ok(to) = socket.local_addr() else { return };
    let mut buffer = [0; DATAGRAM];
    loop {
        let Ok((size, from)) = socket.recv_from(&mut buffer).await else {
            continue;
        };
        let data = buffer[..size].to_vec();
        if arrived.send(Datagram { from, to, data }).await.is_err() {
            return;
        }
    }
}
