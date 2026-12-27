//! The WebSocket transport: the same JSON messages as TCP, one per text
//! frame, so a browser can talk to lucyd through the Vite proxy.

// `impl Future + Send` instead of `async fn` so the session can `tokio::spawn`.
#![allow(clippy::manual_async_fn)]

use std::future::Future;
use std::net::SocketAddr;
use std::time::Duration;

use futures_util::stream::{SplitSink, SplitStream};
use futures_util::{SinkExt, StreamExt};
use lucyd_proto::{Request, ServerMessage};
use tokio::net::{TcpListener, TcpStream};
use tokio::task::JoinSet;
use tokio_tungstenite::tungstenite::handshake::server::{
    Request as HttpRequest, Response as HttpResponse,
};
use tokio_tungstenite::tungstenite::Message;
use tokio_tungstenite::{accept_hdr_async_with_config, WebSocketStream};

use crate::transport::{Connection, MessageReader, MessageWriter, Transport};

const ORIGIN_HEADER: &str = "origin";

/// How long a client gets to complete the HTTP upgrade. A silent connection
/// must not hold up the others.
const HANDSHAKE_TIMEOUT: Duration = Duration::from_secs(5);

/// A WebSocket listener. The handshake only accepts a loopback `Origin`
/// (a local page); a missing one is refused. A public listener accepts any.
pub struct WsTransport {
    listener: TcpListener,
    public: bool,
    /// One task per accepted socket, so a slow handshake blocks nobody.
    handshakes: JoinSet<Option<(WsConnection, SocketAddr)>>,
}

impl WsTransport {
    pub fn new(listener: TcpListener) -> Self {
        Self {
            listener,
            public: false,
            handshakes: JoinSet::new(),
        }
    }

    /// For the pages of a public website: only serve it with `CommandPolicy::Public`.
    pub fn public(listener: TcpListener) -> Self {
        Self {
            public: true,
            ..Self::new(listener)
        }
    }
}

impl Transport for WsTransport {
    type Connection = WsConnection;

    fn accept(
        &mut self,
    ) -> impl Future<Output = std::io::Result<(Self::Connection, SocketAddr)>> + Send {
        async move {
            loop {
                tokio::select! {
                    accepted = self.listener.accept() => {
                        let (stream, peer) = accepted?;
                        let _ = stream.set_nodelay(true);
                        self.handshakes.spawn(handshake(stream, peer, self.public));
                    }
                    Some(done) = self.handshakes.join_next() => {
                        match done {
                            Ok(Some(connection)) => return Ok(connection),
                            Ok(None) => {}
                            Err(error) => tracing::warn!("websocket handshake task failed: {error}"),
                        }
                    }
                }
            }
        }
    }
}

async fn handshake(
    stream: TcpStream,
    peer: SocketAddr,
    public: bool,
) -> Option<(WsConnection, SocketAddr)> {
    match tokio::time::timeout(HANDSHAKE_TIMEOUT, accept(stream, public)).await {
        Ok(Ok(ws)) => Some((WsConnection { ws }, peer)),
        Ok(Err(error)) => {
            tracing::debug!("websocket handshake with {peer} rejected: {error}");
            None
        }
        Err(_) => {
            tracing::debug!("websocket handshake with {peer} timed out");
            None
        }
    }
}

/// Requests are tiny JSON objects: cap the frames so a client cannot make
/// lucyd buffer gigabytes.
const MAX_MESSAGE_SIZE: usize = 1 << 20;

async fn accept(
    stream: TcpStream,
    public: bool,
) -> Result<WebSocketStream<TcpStream>, tokio_tungstenite::tungstenite::Error> {
    let mut config = tokio_tungstenite::tungstenite::protocol::WebSocketConfig::default();
    config.max_message_size = Some(MAX_MESSAGE_SIZE);
    config.max_frame_size = Some(MAX_MESSAGE_SIZE);
    accept_hdr_async_with_config(
        stream,
        |request: &HttpRequest, response: HttpResponse| {
            if public || origin_allowed(request) {
                Ok(response)
            } else {
                Err(HttpResponse::builder()
                    .status(403)
                    .body(Some("origin not allowed".to_string()))
                    .expect("a static 403 response is valid"))
            }
        },
        Some(config),
    )
    .await
}

fn origin_allowed(request: &HttpRequest) -> bool {
    match request.headers().get(ORIGIN_HEADER) {
        // Native clients use the TCP transport; the WebSocket listener is for browsers, which
        // always send an Origin. A request without one is a non-browser peer on the network.
        None => false,
        Some(value) => value.to_str().map(is_local_origin).unwrap_or(false),
    }
}

/// Only loopback hosts may drive lucyd from a browser. This is not
/// authentication: a local non-browser client is as trusted as a TCP one.
fn is_local_origin(origin: &str) -> bool {
    let Some((scheme, _)) = origin.split_once("://") else {
        return false;
    };
    if !scheme.eq_ignore_ascii_case("http") && !scheme.eq_ignore_ascii_case("https") {
        return false;
    }
    let Some(host) = origin_host(origin) else {
        return false;
    };
    ["localhost", "127.0.0.1", "::1"]
        .iter()
        .any(|allowed| host.eq_ignore_ascii_case(allowed))
}

/// The host of an `Origin` header, without scheme, userinfo, port or brackets.
fn origin_host(origin: &str) -> Option<&str> {
    let (_, rest) = origin.split_once("://")?;
    let authority = rest.split(['/', '?', '#']).next().unwrap_or_default();
    // "http://localhost@evil.com" has host evil.com: drop any userinfo.
    let authority = authority.rsplit('@').next().unwrap_or(authority);
    if let Some(bracketed) = authority.strip_prefix('[') {
        bracketed.split(']').next()
    } else {
        authority.split(':').next()
    }
}

pub struct WsConnection {
    ws: WebSocketStream<TcpStream>,
}

impl Connection for WsConnection {
    type Reader = WsReader;
    type Writer = WsWriter;

    fn split(self) -> (Self::Reader, Self::Writer) {
        let (writer, reader) = self.ws.split();
        (WsReader(reader), WsWriter(writer))
    }
}

pub struct WsReader(SplitStream<WebSocketStream<TcpStream>>);

impl MessageReader for WsReader {
    fn recv(&mut self) -> impl Future<Output = Option<Result<Request, String>>> + Send {
        async move {
            loop {
                match self.0.next().await {
                    None => return None,
                    Some(Err(error)) => return Some(Err(error.to_string())),
                    Some(Ok(Message::Text(text))) => {
                        return Some(serde_json::from_str(&text).map_err(|e| e.to_string()));
                    }
                    Some(Ok(Message::Close(_))) => return None,
                    Some(Ok(_)) => continue, // ping/pong/binary carry no request
                }
            }
        }
    }
}

pub struct WsWriter(SplitSink<WebSocketStream<TcpStream>, Message>);

impl MessageWriter for WsWriter {
    fn send(&mut self, message: &ServerMessage) -> impl Future<Output = Result<(), String>> + Send {
        async move {
            let text = serde_json::to_string(message).map_err(|e| e.to_string())?;
            self.0
                .send(Message::text(text))
                .await
                .map_err(|e| e.to_string())
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn loopback_origins_are_allowed() {
        for origin in [
            "http://localhost:4004",
            "https://localhost",
            "http://127.0.0.1:4004",
            "http://[::1]:4004",
        ] {
            assert!(is_local_origin(origin), "{origin} should be allowed");
        }
    }

    #[test]
    fn foreign_origins_are_rejected() {
        for origin in [
            "http://evil.example.com",
            "http://192.168.1.10:4004",
            "http://localhost@evil.com",
            "http://localhost.evil.com",
            "null",
            "not a url",
            "ftp://localhost",
        ] {
            assert!(!is_local_origin(origin), "{origin} should be rejected");
        }
    }

    #[test]
    fn origin_host_strips_scheme_userinfo_port_and_brackets() {
        assert_eq!(origin_host("http://localhost:4004/path"), Some("localhost"));
        assert_eq!(origin_host("http://[::1]:4004"), Some("::1"));
        assert_eq!(origin_host("http://127.0.0.1"), Some("127.0.0.1"));
        assert_eq!(
            origin_host("http://user:pass@127.0.0.1:4004"),
            Some("127.0.0.1")
        );
        assert_eq!(origin_host("http://localhost@evil.com"), Some("evil.com"));
        assert_eq!(origin_host("garbage"), None);
    }

    #[test]
    fn scheme_and_host_are_case_insensitive() {
        assert!(is_local_origin("HTTP://LOCALHOST:4004"));
        assert!(is_local_origin("https://127.0.0.1"));
    }
}
