use std::time::Duration;

use openh264::encoder::{
    BitRate, Complexity, Encoder, EncoderConfig, FrameRate, Profile, RateControlMode, UsageType,
    VuiConfig,
};
use openh264::{OpenH264API, Timestamp};
use openh264_sys2::{
    ENCODER_OPTION_BITRATE, ENCODER_OPTION_MAX_BITRATE, SBitrateInfo, SPATIAL_LAYER_ALL,
};

use crate::picture::Picture;

const MAX_FPS: f32 = 30.0;
const SHRINK_FACTORS: [usize; 3] = [1, 2, 4];
const BPS_PER_PIXEL: f64 = 1.3;
const REGROW_MARGIN: f64 = 1.5;

#[derive(Default)]
pub struct VideoEncoder {
    running: Option<Running>,
    shrink: usize,
}

struct Running {
    encoder: Encoder,
    size: (usize, usize),
    bps: u32,
}

impl VideoEncoder {
    pub fn encode(
        &mut self,
        picture: &Picture,
        at: Duration,
        bps: u32,
        keyframe: bool,
    ) -> Result<Vec<u8>, String> {
        self.shrink = shrink_for(picture.size(), bps, self.shrink);
        match SHRINK_FACTORS[self.shrink] {
            1 => self.encode_at_size(picture, at, bps, keyframe),
            factor => self.encode_at_size(&picture.shrunk(factor), at, bps, keyframe),
        }
    }

    fn encode_at_size(
        &mut self,
        picture: &Picture,
        at: Duration,
        bps: u32,
        keyframe: bool,
    ) -> Result<Vec<u8>, String> {
        let running = match &mut self.running {
            Some(running) if running.size == picture.size() => {
                running.aim_for(bps);
                if keyframe {
                    running.encoder.force_intra_frame();
                }
                running
            }
            other => other.insert(Running::start(picture.size(), bps)?),
        };
        let at = Timestamp::from_millis(at.as_millis() as u64);
        let encoded = running.encoder.encode_at(&picture.planes(), at);
        Ok(encoded.map_err(|e| e.to_string())?.to_vec())
    }
}

pub fn shrink_for((width, height): (usize, usize), bps: u32, current: usize) -> usize {
    let needed = |level: usize| {
        let factor = SHRINK_FACTORS[level];
        (width / factor * (height / factor)) as f64 * BPS_PER_PIXEL
    };
    let last = SHRINK_FACTORS.len() - 1;
    let fits = |level: usize| {
        let margin = if level < current { REGROW_MARGIN } else { 1.0 };
        f64::from(bps) >= needed(level) * margin
    };
    (0..last).find(|&level| fits(level)).unwrap_or(last)
}

impl Running {
    fn start(size: (usize, usize), bps: u32) -> Result<Self, String> {
        let config = EncoderConfig::new()
            .bitrate(BitRate::from_bps(bps))
            .max_frame_rate(FrameRate::from_hz(MAX_FPS))
            .rate_control_mode(RateControlMode::Timestamp)
            .usage_type(UsageType::CameraVideoRealTime)
            .profile(Profile::Baseline)
            .complexity(Complexity::Low)
            .scene_change_detect(false)
            .vui(VuiConfig::bt601());
        let encoder = Encoder::with_api_config(OpenH264API::from_source(), config)
            .map_err(|e| e.to_string())?;
        Ok(Self { encoder, size, bps })
    }

    fn aim_for(&mut self, bps: u32) {
        if bps == self.bps {
            return;
        }
        let raising = [ENCODER_OPTION_MAX_BITRATE, ENCODER_OPTION_BITRATE];
        let lowering = [ENCODER_OPTION_BITRATE, ENCODER_OPTION_MAX_BITRATE];
        for option in if bps > self.bps { raising } else { lowering } {
            let mut info = SBitrateInfo {
                iLayer: SPATIAL_LAYER_ALL,
                iBitrate: bps as i32,
            };
            unsafe {
                self.encoder
                    .raw_api()
                    .set_option(option, (&raw mut info).cast());
            }
        }
        self.bps = bps;
    }
}
