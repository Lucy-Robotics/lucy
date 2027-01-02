use std::path::{Path, PathBuf};

use lucy_api::routes::{Access, RouteTable, matches};

#[test]
fn a_star_matches_any_run_of_characters() {
    assert!(matches("/joint_states", "/joint_states"));
    assert!(matches("*", "/camera/front/compressed"));
    assert!(matches("/*/commands", "/torque_controller/commands"));
    assert!(matches(
        "lucy_msgs/srv/*Config*",
        "lucy_msgs/srv/ListConfigs"
    ));
}

#[test]
fn a_pattern_matches_nothing_more_than_it_says() {
    assert!(!matches("/joint_states", "/joint_states_raw"));
    assert!(!matches("/*/commands", "/torque_controller/commands_x"));
    assert!(!matches("lucy_msgs/srv/*Config*", "lucy_msgs/srv/GetMesh"));
    assert!(!matches("a*a", "a"));
}

fn repo_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../..")
}

#[test]
fn the_core_routes_open_the_joint_states_and_gate_motion() {
    let table = RouteTable::load(&repo_root()).unwrap();
    let states = "sensor_msgs/msg/JointState";
    let trajectory = "trajectory_msgs/msg/JointTrajectory";
    assert!(
        table
            .topic("/joint_states", states, Access::Subscribe)
            .is_some()
    );
    assert!(
        table
            .topic("/joint_states", states, Access::Publish)
            .is_none()
    );
    let motion = table.topic(
        "/arm_controller/joint_trajectory",
        trajectory,
        Access::Publish,
    );
    assert!(motion.is_some_and(|r| r.control && r.module == "core"));
    let followed = table.topic(
        "/arm_controller/joint_trajectory",
        trajectory,
        Access::Subscribe,
    );
    assert!(followed.is_some(), "a panel follows the client in control");
    assert!(
        table
            .service("/config/list", "lucy_msgs/srv/ListConfigs")
            .is_some()
    );
    assert!(
        table
            .service("/config/list", "lucy_msgs/srv/GetMesh")
            .is_none()
    );
    assert!(
        table
            .action("/configure_pipeline", "lucy_msgs/action/ConfigurePipeline")
            .is_some()
    );
    assert!(table.stream.iter().any(|s| s.kind == "joints"));
}

fn fixture(label: &str, installed: Option<&str>) -> PathBuf {
    let root = std::env::temp_dir().join(format!("lucy_api_routes_{}_{label}", std::process::id()));
    std::fs::create_dir_all(root.join("installer")).unwrap();
    std::fs::create_dir_all(root.join(".lucy")).unwrap();
    let topic = |name: &str| {
        format!(
            r#"{{"topic": [{{"name": "{name}", "type": "std_msgs/msg/String", "access": "both"}}]}}"#
        )
    };
    let catalog = format!(
        r#"{{"modules": [
            {{"id": "core", "default": true, "api": {}}},
            {{"id": "teleop", "default": true, "api": {}}},
            {{"id": "video", "default": false, "api": {}}}
        ]}}"#,
        topic("/core"),
        topic("/teleop"),
        topic("/video")
    );
    std::fs::write(root.join("installer/modules.json"), catalog).unwrap();
    let installed_path = root.join(".lucy/installed.json");
    match installed {
        Some(text) => std::fs::write(installed_path, text).unwrap(),
        None => {
            let _ = std::fs::remove_file(installed_path);
        }
    }
    root
}

fn loaded(label: &str, installed: Option<&str>) -> Result<RouteTable, String> {
    let root = fixture(label, installed);
    let table = RouteTable::load(&root);
    std::fs::remove_dir_all(root).unwrap();
    table
}

fn topic_modules(table: &RouteTable) -> Vec<&str> {
    table.topic.iter().map(|r| r.module.as_str()).collect()
}

#[test]
fn only_the_installed_modules_expose_their_routes() {
    let table = loaded("installed", Some(r#"{"modules": ["core", "video"]}"#)).unwrap();
    assert_eq!(topic_modules(&table), ["core", "video"]);
    assert!(
        table
            .topic("/video", "std_msgs/msg/String", Access::Publish)
            .is_some()
    );
    assert!(
        table
            .topic("/teleop", "std_msgs/msg/String", Access::Subscribe)
            .is_none()
    );
}

#[test]
fn a_module_of_the_user_exposes_its_routes() {
    let installed = r#"{"modules": ["core", "my_wave"], "user": [{"id": "my_wave", "api": {
        "topic": [{"name": "/wave", "type": "std_msgs/msg/String", "access": "both"}]}}]}"#;
    let table = loaded("user", Some(installed)).unwrap();
    assert_eq!(topic_modules(&table), ["core", "my_wave"]);
}

#[test]
fn without_an_install_record_the_default_modules_expose_their_routes() {
    let table = loaded("defaults", None).unwrap();
    assert_eq!(topic_modules(&table), ["core", "teleop"]);
}

#[test]
fn a_corrupt_install_record_is_an_error_naming_the_file() {
    let error = loaded("corrupt", Some("{")).unwrap_err();
    assert!(error.contains("installed.json"), "{error}");
}

#[test]
fn the_ghost_target_pose_is_open_both_ways() {
    let table = RouteTable::load(&repo_root()).unwrap();
    for access in [Access::Subscribe, Access::Publish] {
        assert!(
            table
                .topic("/lucy/target_pose", "sensor_msgs/msg/JointState", access)
                .is_some(),
            "the panel cannot {access:?} the ghost's pose"
        );
    }
}
