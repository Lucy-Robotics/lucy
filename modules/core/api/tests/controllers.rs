use lucy_api::controllers::*;

fn names(list: &[&str]) -> Vec<String> {
    list.iter().map(|s| s.to_string()).collect()
}

fn controller<'a>(
    name: &'a str,
    state: &'a str,
    kind: &'a str,
    claimed: &'a [String],
) -> LoadedController<'a> {
    LoadedController {
        name,
        state,
        kind,
        claimed_interfaces: claimed,
    }
}

#[test]
fn only_active_trajectory_controllers_get_a_route() {
    let claimed = names(&["shoulder/position", "elbow/position"]);
    let routes = routes_from([
        controller("arm_controller", "active", TRAJECTORY_CONTROLLER, &claimed),
        controller(
            "idle_controller",
            "inactive",
            TRAJECTORY_CONTROLLER,
            &claimed,
        ),
        controller(
            "joint_state_broadcaster",
            "active",
            "joint_state_broadcaster/JointStateBroadcaster",
            &[],
        ),
    ]);
    assert_eq!(
        routes,
        vec![ControllerRoute {
            topic: "/arm_controller/joint_trajectory".into(),
            joints: names(&["shoulder", "elbow"])
        }]
    );
}

#[test]
fn only_a_robot_without_any_trajectory_controller_has_no_pose_to_hold() {
    let claimed = names(&["shoulder/position"]);
    let idle = controller("arm", "inactive", TRAJECTORY_CONTROLLER, &claimed);
    assert!(!Controllers::default().none_loaded);
    assert!(!Controllers::from_loaded(vec![idle]).none_loaded);
    assert!(Controllers::from_loaded(vec![]).none_loaded);
}

#[test]
fn a_route_keeps_only_position_interfaces() {
    let claimed = names(&["wrist/velocity", "wrist/position"]);
    let routes = routes_from([controller(
        "arm_controller",
        "active",
        TRAJECTORY_CONTROLLER,
        &claimed,
    )]);
    assert_eq!(routes[0].joints, names(&["wrist"]));
}

#[test]
fn positions_follow_the_controller_joint_order() {
    let route = ControllerRoute {
        topic: String::new(),
        joints: names(&["elbow", "shoulder"]),
    };
    let order = names(&["shoulder", "elbow", "wrist"]);
    assert_eq!(
        positions_for(&route, &order, &[1.0, 2.0, 3.0]),
        Some(vec![2.0, 1.0])
    );
}

#[test]
fn a_target_with_another_joint_count_is_refused() {
    let route = ControllerRoute {
        topic: String::new(),
        joints: names(&["shoulder"]),
    };
    assert_eq!(
        positions_for(&route, &names(&["shoulder", "elbow"]), &[1.0]),
        None
    );
}

#[test]
fn a_controller_joint_missing_from_the_states_is_refused() {
    let route = ControllerRoute {
        topic: String::new(),
        joints: names(&["gripper"]),
    };
    assert_eq!(positions_for(&route, &names(&["shoulder"]), &[1.0]), None);
}
