use r2r::qos::{DurabilityPolicy, ReliabilityPolicy};
use r2r::{Node, QosProfile};

use super::protocol::QosRequest;

pub fn requested(request: &QosRequest) -> QosProfile {
    let mut qos = QosProfile::default();
    if request.durability.as_deref() == Some("transient_local") {
        qos = qos.transient_local();
    }
    if request.reliability.as_deref() == Some("best_effort") {
        qos = qos.best_effort();
    }
    match request.depth {
        Some(depth) if depth > 0 => qos.keep_last(depth),
        _ => qos,
    }
}

pub fn advertised(latch: bool) -> QosProfile {
    match latch {
        true => QosProfile::default().keep_last(1).transient_local(),
        false => QosProfile::default(),
    }
}

pub fn matching_publishers(node: &Node, topic: &str) -> QosProfile {
    let publishers = node
        .get_publishers_info_by_topic(topic, false)
        .unwrap_or_default();
    let mut qos = QosProfile::default();
    if publishers
        .iter()
        .any(|p| p.qos_profile.durability == DurabilityPolicy::TransientLocal)
    {
        qos = qos.transient_local();
    }
    if publishers
        .iter()
        .any(|p| p.qos_profile.reliability == ReliabilityPolicy::BestEffort)
    {
        qos = qos.best_effort();
    }
    qos
}
