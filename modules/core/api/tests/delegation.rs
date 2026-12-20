use lucy_api::delegation::{duration_ms, frame_for};
use lucy_api::routes::RouteTable;

fn names(list: &[&str]) -> Vec<String> {
    list.iter().map(|&n| n.to_owned()).collect()
}

#[test]
fn a_delegated_pose_is_put_in_the_robot_joint_order() {
    let frame = frame_for(
        &names(&["elbow", "shoulder"]),
        &names(&["shoulder", "elbow"]),
        &[0.5, 0.25],
        &[0.0, 0.0],
        50,
    )
    .unwrap();
    assert_eq!(frame.joints, vec![0.25, 0.5]);
    assert_eq!(frame.duration_ms, 50);
}

#[test]
fn a_joint_the_pose_leaves_out_holds_its_measured_position_and_unknown_joints_are_dropped() {
    let frame = frame_for(
        &names(&["elbow", "shoulder"]),
        &names(&["shoulder", "wrist"]),
        &[0.5, 9.0],
        &[0.125, 0.0],
        50,
    )
    .unwrap();
    assert_eq!(frame.joints, vec![0.125, 0.5]);
}

#[test]
fn a_pose_without_a_measured_fallback_or_with_a_bad_number_is_not_sent() {
    let order = names(&["elbow", "shoulder"]);
    assert!(frame_for(&order, &names(&["shoulder"]), &[0.5], &[], 50).is_none());
    assert!(frame_for(&order, &order, &[f64::NAN, 0.0], &[0.0, 0.0], 50).is_none());
    assert!(frame_for(&[], &order, &[0.0, 0.0], &[], 50).is_none());
}

#[test]
fn the_step_duration_is_clamped_to_the_frame_field() {
    assert_eq!(duration_ms(0, 50_000_000), 50);
    assert_eq!(duration_ms(2, 500_000_000), 2500);
    assert_eq!(duration_ms(-1, 0), 0);
    assert_eq!(duration_ms(1000, 0), u16::MAX);
}

#[test]
fn a_module_offers_a_delegation_by_name() {
    let table: RouteTable = serde_json::from_str(
        r#"{"delegate": [{"name": "teleop_leader", "targets": "/t", "follow": "/f"}]}"#,
    )
    .unwrap();
    assert_eq!(table.delegate("teleop_leader").unwrap().follow, "/f");
    assert!(table.delegate("other").is_none());
}
