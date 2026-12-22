use std::ops::{Deref, DerefMut};
use std::time::Duration;

use firmware_core::data::SharedTable;

const RETRY_PERIOD: Duration = Duration::from_millis(200);

pub fn node_name() -> String {
    std::env::args()
        .nth(1)
        .or_else(|| std::env::var("LUCY_NODE_NAME").ok())
        .filter(|n| !n.is_empty())
        .unwrap_or_else(|| "lucy".to_string())
}

/// POSIX shm name of a ros2_control node: `/<node>.domain<ROS_DOMAIN_ID>`.
///
/// The domain keeps robots on separate ROS domains of one host on separate segments.
/// ROS_DOMAIN_ID unset or not a plain number counts as 0. When `LUCY_SHM` is set
/// (multi-instance setups driven by lucyd) it wins verbatim and the derivation is
/// skipped. lucy_ros2_control_hardware builds the same name (`lucy_shm_name` in
/// shared_memory_channel.cpp): keep both in step.
pub fn shm_name(node: &str) -> String {
    shm_name_with_override(
        node,
        std::env::var("ROS_DOMAIN_ID").ok().as_deref(),
        std::env::var("LUCY_SHM").ok().as_deref(),
    )
}

fn shm_name_with_override(node: &str, domain: Option<&str>, shm_override: Option<&str>) -> String {
    if let Some(name) = shm_override.filter(|s| !s.is_empty()) {
        return if name.starts_with('/') {
            name.to_string()
        } else {
            format!("/{name}")
        };
    }
    shm_name_in_domain(node, domain)
}

fn shm_name_in_domain(node: &str, domain: Option<&str>) -> String {
    let domain = domain
        .filter(|d| !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit()))
        .and_then(|d| d.parse::<u32>().ok())
        .unwrap_or(0);
    format!("/{}.domain{domain}", node.trim_start_matches('/'))
}

pub struct Shm {
    table: SharedTable,
    _map: Mapping,
}

impl Shm {
    pub fn attach(node: &str) -> Self {
        let mut link = ShmLink::new(node);
        loop {
            if let Some(shm) = link.try_attach() {
                return shm;
            }
            std::thread::sleep(RETRY_PERIOD);
        }
    }
}

pub struct ShmLink {
    name: String,
    last_error: String,
}

impl ShmLink {
    pub fn new(node: &str) -> Self {
        Self {
            name: shm_name(node),
            last_error: String::new(),
        }
    }

    pub fn try_attach(&mut self) -> Option<Shm> {
        let name = &self.name;
        match try_attach(name) {
            Ok(shm) => {
                println!("Attached to shared memory {name}");
                Some(shm)
            }
            Err(error) => {
                if error != self.last_error {
                    eprintln!(
                        "Waiting for shared memory {name} from the ROS 2 hardware interface: {error}"
                    );
                    self.last_error = error;
                }
                None
            }
        }
    }
}

#[cfg(unix)]
mod posix;
#[cfg(unix)]
use posix::{Mapping, try_attach};
#[cfg(windows)]
mod windows;
#[cfg(windows)]
use windows::{Mapping, try_attach};

impl Deref for Shm {
    type Target = SharedTable;

    fn deref(&self) -> &SharedTable {
        &self.table
    }
}

impl DerefMut for Shm {
    fn deref_mut(&mut self) -> &mut SharedTable {
        &mut self.table
    }
}

#[cfg(test)]
mod tests {
    #[cfg(unix)]
    use super::posix::Segment;
    #[cfg(windows)]
    use super::windows::Segment;
    use super::{ShmLink, shm_name, shm_name_in_domain, shm_name_with_override};

    fn test_node(case: &str) -> String {
        format!("lt{}{case}", std::process::id())
    }

    #[test]
    fn missing_segment_is_not_attached() {
        let mut link = ShmLink::new(&test_node("m"));
        assert!(link.try_attach().is_none());
        assert!(link.try_attach().is_none());
    }

    #[test]
    fn segment_created_later_gets_attached() {
        let node = test_node("c");
        let mut link = ShmLink::new(&node);
        assert!(link.try_attach().is_none());
        let _segment = Segment::create(&shm_name(&node));
        assert!(link.try_attach().is_some());
    }

    // lucy_ros2_control_hardware's test_shared_memory_channel.cpp (LucyShmName) checks the same cases.
    #[test]
    fn name_carries_the_ros_domain() {
        assert_eq!(shm_name_in_domain("so_arm", Some("3")), "/so_arm.domain3");
        assert_eq!(shm_name_in_domain("/so_arm", Some("3")), "/so_arm.domain3");
        assert_eq!(shm_name_in_domain("so_arm", Some("07")), "/so_arm.domain7");
    }

    // lucy_ros2_control_hardware's test_shared_memory_channel.cpp (LucyShmName::ShmOverrideWinsOverTheDerivedName)
    // checks the same cases.
    #[test]
    fn shm_override_wins_over_the_derived_name() {
        assert_eq!(
            shm_name_with_override("so_arm", Some("3"), Some("/so_arm.robot1")),
            "/so_arm.robot1"
        );
        assert_eq!(
            shm_name_with_override("other_node", Some("3"), Some("/so_arm.robot1")),
            "/so_arm.robot1"
        );
        // A bare override gets the leading slash.
        assert_eq!(
            shm_name_with_override("so_arm", Some("3"), Some("so_arm.robot2")),
            "/so_arm.robot2"
        );
        // Empty override means unset.
        assert_eq!(
            shm_name_with_override("so_arm", Some("3"), Some("")),
            "/so_arm.domain3"
        );
        assert_eq!(
            shm_name_with_override("so_arm", Some("3"), None),
            "/so_arm.domain3"
        );
    }

    #[test]
    fn missing_or_invalid_domain_is_zero() {
        for domain in [
            None,
            Some(""),
            Some("abc"),
            Some("3x"),
            Some("-1"),
            Some("+3"),
        ] {
            assert_eq!(
                shm_name_in_domain("so_arm", domain),
                "/so_arm.domain0",
                "{domain:?}"
            );
        }
    }
}
