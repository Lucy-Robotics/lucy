//! Transport-agnostic connection traits. The TCP and WebSocket listeners both
//! produce a [`Connection`]; the session logic in `crate::session` only sees
//! the traits below.

// The futures must be `Send` for `tokio::spawn`, which plain `async fn` in a
// trait does not guarantee, hence the `impl Future + Send` signatures.
#![allow(clippy::manual_async_fn)]

use std::future::Future;
use std::net::SocketAddr;

use lucyd_proto::{Request, ServerMessage};
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader, Lines};
use tokio::net::tcp::{OwnedReadHalf, OwnedWriteHalf};
use tokio::net::TcpStream;

/// Reading half of an accepted connection: one framed request at a time.
pub trait MessageReader: Send {
    /// Wait for the next client message. `None` means the peer went away.
    fn recv(&mut self) -> impl Future<Output = Option<Result<Request, String>>> + Send;
}

/// Writing half of an accepted connection.
pub trait MessageWriter: Send {
    /// Send one server message. `Err` means the peer is gone.
    fn send(&mut self, message: &ServerMessage) -> impl Future<Output = Result<(), String>> + Send;
}

/// An accepted connection, split into its reading and writing halves.
pub trait Connection: Sized + Send + 'static {
    type Reader: MessageReader;
    type Writer: MessageWriter;

    fn split(self) -> (Self::Reader, Self::Writer);
}

/// A listener that accepts connections.
pub trait Transport: Send {
    type Connection: Connection;

    /// Wait for the next connection. The returned address is the peer's.
    fn accept(
        &mut self,
    ) -> impl Future<Output = std::io::Result<(Self::Connection, SocketAddr)>> + Send;
}

/// The newline-delimited JSON transport lucyctl and lucy-tui speak.
pub struct TcpTransport {
    listener: tokio::net::TcpListener,
}

impl TcpTransport {
    pub fn new(listener: tokio::net::TcpListener) -> Self {
        Self { listener }
    }
}

impl Transport for TcpTransport {
    type Connection = TcpConnection;

    fn accept(
        &mut self,
    ) -> impl Future<Output = std::io::Result<(Self::Connection, SocketAddr)>> + Send {
        async move {
            let (stream, peer) = self.listener.accept().await?;
            let _ = stream.set_nodelay(true);
            Ok((TcpConnection { stream }, peer))
        }
    }
}

pub struct TcpConnection {
    stream: TcpStream,
}

impl Connection for TcpConnection {
    type Reader = TcpReader;
    type Writer = TcpWriter;

    fn split(self) -> (Self::Reader, Self::Writer) {
        let (read, write) = self.stream.into_split();
        (TcpReader(BufReader::new(read).lines()), TcpWriter(write))
    }
}

pub struct TcpReader(Lines<BufReader<OwnedReadHalf>>);

impl MessageReader for TcpReader {
    fn recv(&mut self) -> impl Future<Output = Option<Result<Request, String>>> + Send {
        async move {
            match self.0.next_line().await {
                Ok(Some(line)) => {
                    Some(serde_json::from_str(&line).map_err(|error| error.to_string()))
                }
                Ok(None) | Err(_) => None,
            }
        }
    }
}

pub struct TcpWriter(OwnedWriteHalf);

impl MessageWriter for TcpWriter {
    fn send(&mut self, message: &ServerMessage) -> impl Future<Output = Result<(), String>> + Send {
        async move {
            let Ok(mut line) = serde_json::to_string(message) else {
                return Ok(());
            };
            line.push('\n');
            self.0
                .write_all(line.as_bytes())
                .await
                .map_err(|error| error.to_string())
        }
    }
}
