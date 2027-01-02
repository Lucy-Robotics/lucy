use tokio::sync::mpsc;

use crate::robot::{ControlReply, DelegationRequest, Request, RobotLink};

const NO_DELEGATION: &str = "the loopback robot has nothing to delegate to";

pub fn loopback() -> RobotLink {
    let (link, requests) = RobotLink::new();
    tokio::spawn(run_loopback(link.clone(), requests.control));
    tokio::spawn(refuse_delegations(requests.delegations));
    link
}

async fn refuse_delegations(mut requests: mpsc::UnboundedReceiver<DelegationRequest>) {
    while let Some(request) = requests.recv().await {
        let refused = if request.name.is_some() {
            NO_DELEGATION
        } else {
            ""
        };
        let _ = request.reply.send(refused.into());
    }
}

async fn run_loopback(link: RobotLink, mut requests: mpsc::UnboundedReceiver<Request>) {
    let mut targets = link.targets.subscribe();
    loop {
        tokio::select! {
            changed = targets.changed() => {
                if changed.is_err() {
                    return;
                }
                let frame = link.active_target(targets.borrow_and_update().as_ref());
                if let Some(frame) = frame {
                    let _ = link.states.send(frame);
                }
            }
            request = requests.recv() => match request {
                Some(Request::Control { client_id, acquire, reply }) => {
                    link.active_client.send_modify(|active| {
                        if acquire {
                            *active = client_id;
                        } else if *active == client_id {
                            active.clear();
                        }
                    });
                    let active_client = link.active_client.borrow().clone();
                    let _ = reply.send(ControlReply { active_client, refused: String::new() });
                }
                Some(Request::Goodbye(client_id)) => {
                    link.active_client.send_if_modified(|active| {
                        let leaving = *active == client_id;
                        if leaving {
                            active.clear();
                        }
                        leaving
                    });
                }
                None => return,
            },
        }
    }
}
