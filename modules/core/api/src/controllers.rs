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

/// What controller_manager last answered; the default is "not known yet".
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Controllers {
    pub routes: Vec<ControllerRoute>,
    /// No joint follows trajectories, as on a car: there is no pose to hold.
    pub none_loaded: bool,
}

impl Controllers {
    pub fn from_loaded(loaded: Vec<LoadedController>) -> Self {
        Self {
            none_loaded: !loaded.iter().any(|c| c.kind == TRAJECTORY_CONTROLLER),
            routes: routes_from(loaded),
        }
    }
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
