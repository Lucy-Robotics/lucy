// Copyright 2026 Lucy Robotics Team
//
// SPDX-License-Identifier: GPL-3.0-only

use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use futures_util::StreamExt;
use futures_util::stream::{self, BoxStream};
use r2r::lucy_msgs::action::MoveJoints;
use r2r::lucy_msgs::srv::PlanMove;
use r2r::uuid::Uuid;
use r2r::{ActionServerGoalRequest, Node, QosProfile};
use tokio::time::MissedTickBehavior;

use crate::arm::Controllers;
use crate::planner::Planner;

pub type SharedNode = Arc<Mutex<Node>>;

const TICK: Duration = Duration::from_millis(50);
const DISCOVERY_TICKS: u64 = 20;

type Request = ActionServerGoalRequest<MoveJoints::Action>;

enum Event {
    Goal(Request),
    Cancel(Uuid, r2r::ActionServerCancelRequest),
    Reference(Box<r2r::control_msgs::msg::JointTrajectoryControllerState>),
    Client(String),
    Urdf(String),
    Preview(Box<r2r::ServiceRequest<PlanMove::Service>>),
    Tick,
}

pub async fn serve() -> r2r::Result<()> {
    let mut node = Node::create(r2r::Context::create()?, "lucy_planner", "")?;
    let latched = QosProfile::default()
        .keep_last(1)
        .reliable()
        .transient_local();
    let goals = node.create_action_server::<MoveJoints::Action>("/lucy/move_joints")?;
    let clients =
        node.subscribe::<r2r::std_msgs::msg::String>("/lucy/active_client", latched.clone())?;
    let urdfs = node.subscribe::<r2r::std_msgs::msg::String>("/robot_description", latched)?;
    let previews = node
        .create_service::<PlanMove::Service>("/lucy/plan_move", QosProfile::services_default())?;
    let list = node.create_client(
        "/controller_manager/list_controllers",
        QosProfile::services_default(),
    )?;
    let node: SharedNode = Arc::new(Mutex::new(node));
    let spun = node.clone();
    std::thread::spawn(move || {
        loop {
            spun.lock().unwrap().spin_once(Duration::from_millis(2));
            std::thread::sleep(Duration::from_millis(2));
        }
    });

    let mut planner = Planner {
        epoch: Instant::now(),
        controllers: Controllers {
            list,
            publishers: Default::default(),
            node: node.clone(),
        },
        references: Default::default(),
        routes: Vec::new(),
        urdf: String::new(),
        client: String::new(),
        motion: None,
        next: None,
    };
    let mut ticker = tokio::time::interval(TICK);
    ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
    let ticks = stream::unfold(ticker, |mut ticker| async {
        ticker.tick().await;
        Some((Event::Tick, ticker))
    });
    let mut events = stream::SelectAll::<BoxStream<Event>>::new();
    events.push(goals.map(Event::Goal).boxed());
    events.push(clients.map(|m| Event::Client(m.data)).boxed());
    events.push(urdfs.map(|m| Event::Urdf(m.data)).boxed());
    events.push(previews.map(|r| Event::Preview(Box::new(r))).boxed());
    events.push(ticks.boxed());
    let mut watched = std::collections::BTreeSet::new();
    let mut ticked = 0_u64;

    while let Some(event) = events.next().await {
        match event {
            Event::Goal(request) => {
                let goal = request.goal.clone();
                let Ok((handle, cancels)) = request.accept() else {
                    continue;
                };
                let uuid = handle.uuid;
                events.push(
                    cancels
                        .map(move |cancel| Event::Cancel(uuid, cancel))
                        .boxed(),
                );
                planner.queue(handle, goal).await;
            }
            Event::Cancel(goal, request) => {
                request.accept();
                planner.cancel(goal);
            }
            Event::Reference(state) => planner.references.record(*state),
            Event::Client(client) => {
                if client != planner.client {
                    planner.abort("control of the robot changed hands");
                    planner.client = client;
                }
            }
            Event::Urdf(urdf) => {
                planner.abort("the robot changed");
                planner.urdf = urdf;
            }
            Event::Preview(request) => {
                let response = planner.preview(&request.message);
                let _ = request.respond(response);
            }
            Event::Tick => {
                ticked += 1;
                if planner.motion.is_none() && ticked.is_multiple_of(DISCOVERY_TICKS) {
                    planner.routes = planner.controllers.routes().await.unwrap_or_default();
                    for route in &planner.routes {
                        let topic = route
                            .topic
                            .replace("/joint_trajectory", "/controller_state");
                        if watched.insert(topic.clone()) {
                            let states = node
                                .lock()
                                .unwrap()
                                .subscribe(&topic, QosProfile::default())?;
                            events.push(states.map(|m| Event::Reference(Box::new(m))).boxed());
                        }
                    }
                }
                planner.tick().await;
            }
        }
    }
    Ok(())
}
