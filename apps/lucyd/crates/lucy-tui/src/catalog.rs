#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Section {
    Backend,
    Robot,
    Interfaces,
    Tools,
}

impl Section {
    pub const ALL: [Section; 4] = [
        Section::Backend,
        Section::Robot,
        Section::Interfaces,
        Section::Tools,
    ];

    pub fn title(self) -> &'static str {
        match self {
            Section::Backend => "Backend",
            Section::Robot => "Robot",
            Section::Interfaces => "Control Interfaces",
            Section::Tools => "Tools",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Link {
    pub name: &'static str,
    pub url: &'static str,
}

pub const ADD_ROBOT: Link = Link {
    name: "Add yours",
    url: "https://github.com/Lucy-Robotics/lucy",
};
pub const ADD_INTERFACE: Link = Link {
    name: "Add yours",
    url:
        "https://docs.lucy-robotics.com/share/p1x9ikjkhf/p/creating-a-new-lucy-interface-aI3ImXSwM7",
};

pub const SIMULATION_UNIT: &str = "lucy.simulation@";
pub const WINDOW_UNIT: &str = "gazebo.window@";
pub const HARDWARE_UNIT: &str = "lucy.hardware@";
pub const PANEL_UNIT: &str = "control_panel.dev";
pub const PANEL_SESSION: &str = "control_panel.session";
pub const PANEL_URL: &str = "http://localhost:4004";
pub const DEFAULT_ROBOT: &str = "so_arm101_urdf";

const UNITS: [(&str, &str); 9] = [
    ("lucy.emulator@", "Emulator"),
    (SIMULATION_UNIT, "Gazebo"),
    ("lucy.mujoco@", "MuJoCo"),
    ("lucy.emulated_hardware@", "Emulated Hardware (MuJoCo)"),
    (HARDWARE_UNIT, "Hardware"),
    (PANEL_UNIT, "Control Panel"),
    ("ros_gui.rviz@", "Visualizer (RViz)"),
    ("navigation.nav@", "Navigation"),
    ("oak_camera.camera@", "OAK Camera"),
];

const STAGES: [(&str, &str); 6] = [
    ("core.api", "Starting the Universal API"),
    ("core.config", "Starting config services"),
    ("core.rsp", "Building robot model"),
    ("control", "Starting controller manager"),
    ("bridge", "Starting bridges"),
    ("controllers", "Activating controllers"),
];

fn find(table: &[(&str, &'static str)], id: &str) -> Option<(usize, &'static str)> {
    let position = table.iter().position(|(known, _)| *known == id)?;
    Some((position, table[position].1))
}

pub fn unit_label(unit: &str) -> &str {
    find(&UNITS, unit).map_or(unit.trim_end_matches('@'), |(_, label)| label)
}

pub fn unit_rank(unit: &str) -> usize {
    find(&UNITS, unit).map_or(UNITS.len(), |(rank, _)| rank)
}

pub fn stage(unit: &str) -> Option<(usize, &'static str)> {
    let template = unit.split('@').next().unwrap_or(unit);
    find(&STAGES, template).or_else(|| {
        let (_, name) = template.split_once('.')?;
        let name = if name.starts_with("bridge_") {
            "bridge"
        } else {
            name
        };
        find(&STAGES, name)
    })
}
