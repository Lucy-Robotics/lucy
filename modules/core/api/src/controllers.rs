pub const TRAJECTORY_CONTROLLER: &str = "joint_trajectory_controller/JointTrajectoryController";

pub struct LoadedController<'a> {
    pub name: &'a str,
    pub state: &'a str,
    pub kind: &'a str,
    pub claimed_interfaces: &'a [String],
}

#[derive(Debug, Clone, PartialEq)]
pub struct ControllerRoute {
    pub topic: String,
    pub joints: Vec<String>,
}

pub fn routes_from<'a>(
    controllers: impl IntoIterator<Item = LoadedController<'a>>,
) -> Vec<ControllerRoute> {
    controllers
        .into_iter()
        .filter(|c| c.state == "active" && c.kind == TRAJECTORY_CONTROLLER)
        .map(|c| ControllerRoute {
            topic: format!("/{}/joint_trajectory", c.name),
            joints: c
                .claimed_interfaces
                .iter()
                .filter_map(|i| i.strip_suffix("/position"))
                .map(str::to_owned)
                .collect(),
        })
        .filter(|route| !route.joints.is_empty())
        .collect()
}

pub fn positions_for(
    route: &ControllerRoute,
    joint_order: &[String],
    targets: &[f32],
) -> Option<Vec<f64>> {
    if joint_order.len() != targets.len() {
        return None;
    }
    route
        .joints
        .iter()
        .map(|joint| {
            joint_order
                .iter()
                .position(|name| name == joint)
                .map(|i| f64::from(targets[i]))
        })
        .collect()
}
