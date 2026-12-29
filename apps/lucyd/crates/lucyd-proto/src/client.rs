use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};

use anyhow::{anyhow, bail, Context, Result};
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::net::tcp::{OwnedReadHalf, OwnedWriteHalf};
use tokio::net::TcpStream;
use tokio::sync::{mpsc, oneshot};

use crate::message::{Command, Event, Reply, Request, ServerMessage, PROTO_VERSION};

type Pending = Arc<Mutex<Option<HashMap<u64, oneshot::Sender<Result<Reply, String>>>>>>;

pub struct Client {
    writer: tokio::sync::Mutex<OwnedWriteHalf>,
    pending: Pending,
    next_id: AtomicU64,
}

impl Client {
    pub async fn connect(addr: SocketAddr) -> Result<(Client, mpsc::UnboundedReceiver<Event>)> {
        let stream = TcpStream::connect(addr)
            .await
            .with_context(|| format!("cannot reach lucyd at {addr}"))?;
        stream.set_nodelay(true)?;
        let (read, write) = stream.into_split();
        let pending: Pending = Arc::new(Mutex::new(Some(HashMap::new())));
        let (events_tx, events_rx) = mpsc::unbounded_channel();
        tokio::spawn(read_messages(read, pending.clone(), events_tx));
        let client = Client {
            writer: tokio::sync::Mutex::new(write),
            pending,
            next_id: AtomicU64::new(1),
        };
        Ok((client, events_rx))
    }

    pub async fn request(&self, command: Command) -> Result<Reply> {
        let id = self.next_id.fetch_add(1, Ordering::Relaxed);
        let (tx, rx) = oneshot::channel();
        self.pending
            .lock()
            .unwrap()
            .as_mut()
            .ok_or_else(|| anyhow!("lucyd closed the connection"))?
            .insert(id, tx);
        let mut line = serde_json::to_string(&Request { id, command })?;
        line.push('\n');
        if let Err(error) = self.writer.lock().await.write_all(line.as_bytes()).await {
            if let Some(map) = self.pending.lock().unwrap().as_mut() {
                map.remove(&id);
            }
            return Err(error.into());
        }
        rx.await
            .map_err(|_| anyhow!("lucyd closed the connection"))?
            .map_err(|error| anyhow!(error))
    }

    pub async fn hello(&self) -> Result<Reply> {
        let reply = self
            .request(Command::Hello {
                proto: PROTO_VERSION,
            })
            .await?;
        match &reply {
            Reply::Hello { proto, .. } if *proto == PROTO_VERSION => Ok(reply),
            Reply::Hello { proto, .. } => {
                bail!("lucyd speaks protocol {proto}, this client {PROTO_VERSION}")
            }
            other => bail!("unexpected hello reply {other:?}"),
        }
    }
}

async fn read_messages(
    read: OwnedReadHalf,
    pending: Pending,
    events: mpsc::UnboundedSender<Event>,
) {
    let mut lines = BufReader::new(read).lines();
    while let Ok(Some(line)) = lines.next_line().await {
        match serde_json::from_str::<ServerMessage>(&line) {
            Ok(ServerMessage::Response { id, reply, error }) => {
                let waiting = pending
                    .lock()
                    .unwrap()
                    .as_mut()
                    .and_then(|map| map.remove(&id));
                if let Some(tx) = waiting {
                    let result = match (reply, error) {
                        (_, Some(error)) => Err(error),
                        (Some(reply), None) => Ok(reply),
                        (None, None) => Err("empty response".to_string()),
                    };
                    let _ = tx.send(result);
                }
            }
            Ok(ServerMessage::Event { event }) => {
                let _ = events.send(event);
            }
            Err(_) => continue,
        }
    }
    pending.lock().unwrap().take();
}
