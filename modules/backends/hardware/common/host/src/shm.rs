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

/// Segment of a ros2_control node: a POSIX shm name, or a file path.
///
/// `LUCY_SHM_DIR` (set per instance by lucyd, `%t/%i/shm`) makes it the file
/// `<dir>/<node>.shm`: one file per node, inside the instance's runtime directory.
/// Otherwise it is the POSIX shm name `/<node>.domain<ROS_DOMAIN_ID>` (unset or not a
/// plain number counts as 0), or `LUCY_SHM` verbatim when set. On Windows,
/// `LUCY_SHM_DIR` gives the mapping name of `windows_name` instead of a file path.
/// lucy_ros2_control_hardware builds the same name (`lucy_shm_name` in
/// shared_memory_channel.cpp): keep both in step.
pub fn shm_name(node: &str) -> String {
    shm_name_with_override(
        node,
        std::env::var("ROS_DOMAIN_ID").ok().as_deref(),
        std::env::var("LUCY_SHM").ok().as_deref(),
        std::env::var("LUCY_SHM_DIR").ok().as_deref(),
    )
}

/// A name with a `/` past its first character is a file path, not a POSIX shm name.
#[cfg(unix)]
fn is_file_path(name: &str) -> bool {
    name.get(1..).is_some_and(|rest| rest.contains('/'))
}

fn shm_name_with_override(
    node: &str,
    domain: Option<&str>,
    shm_override: Option<&str>,
    shm_dir: Option<&str>,
) -> String {
    if let Some(dir) = shm_dir.filter(|s| !s.is_empty()) {
        return if cfg!(windows) {
            windows_name(node, dir)
        } else {
            format!(
                "{}/{}.shm",
                dir.trim_end_matches('/'),
                node.trim_start_matches('/')
            )
        };
    }
    if let Some(name) = shm_override.filter(|s| !s.is_empty()) {
        return if name.starts_with('/') {
            name.to_string()
        } else {
            format!("/{name}")
        };
    }
    shm_name_in_domain(node, domain)
}

/// Windows mapping name for `LUCY_SHM_DIR`: `/<node>.dir<hash>`, where `<hash>` is the
/// FNV-1a 64 of the directory string (trailing `/` and `\` trimmed) in 16 lowercase hex
/// digits. One mapping per node and per instance directory. `lucy_shm_windows_name` in
/// shared_memory_channel.cpp builds the same name.
fn windows_name(node: &str, dir: &str) -> String {
    let hash = dir
        .trim_end_matches(['/', '\\'])
        .bytes()
        .fold(0xcbf2_9ce4_8422_2325_u64, |hash, byte| {
            (hash ^ u64::from(byte)).wrapping_mul(0x0000_0100_0000_01b3)
        });
    format!("/{}.dir{hash:016x}", node.trim_start_matches('/'))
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
    identity: Identity,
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
        Self::at(shm_name(node))
    }

    /// Link to the segment `name` as `shm_name` gives it (a POSIX shm name or a file path).
    pub fn at(name: impl Into<String>) -> Self {
        Self {
            name: name.into(),
            last_error: String::new(),
        }
    }

    pub fn name(&self) -> &str {
        &self.name
    }

    /// True when `shm` is no longer the segment published under this link's name:
    /// lucy_ros2_control_hardware unlinked it (clean stop) or unlinked and recreated it (restart,
    /// crash recovery). Always false on Windows, where a mapping cannot be replaced while
    /// the bridge holds it. On macOS a POSIX shm object recreated under the same name can
    /// keep the identity of the unlinked one, so only its removal is seen there; a file
    /// segment (`LUCY_SHM_DIR`, as lucyd runs it) is seen in both cases. An error other
    /// than "not found" keeps the segment.
    pub fn superseded(&self, shm: &Shm) -> bool {
        match current_identity(&self.name) {
            Ok(Some(identity)) => identity != shm.identity,
            Ok(None) => true,
            Err(_) => false,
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
use posix::{Identity, Mapping, current_identity, try_attach};
#[cfg(windows)]
mod windows;
#[cfg(windows)]
use windows::{Identity, Mapping, current_identity, try_attach};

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
    #[cfg(unix)]
    use firmware_core::data::ShmHeader;

    #[cfg(unix)]
    use super::posix::write_layout_version;
    use super::{ShmLink, shm_name, shm_name_in_domain, shm_name_with_override, windows_name};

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

    #[cfg(unix)]
    #[test]
    fn an_unlinked_or_recreated_shm_object_is_superseded() {
        let node = test_node("s");
        let mut link = ShmLink::new(&node);
        let segment = Segment::create(&shm_name(&node));
        let shm = link.try_attach().unwrap();
        assert!(!link.superseded(&shm));
        drop(segment);
        assert!(link.superseded(&shm), "unlinked");
        // macOS can give the recreated object the unlinked one's identity (see superseded).
        #[cfg(not(target_os = "macos"))]
        {
            let _segment = Segment::create(&shm_name(&node));
            assert!(link.superseded(&shm), "recreated while still mapped");
            let current = link.try_attach().unwrap();
            assert!(!link.superseded(&current));
        }
    }

    #[cfg(unix)]
    #[test]
    fn a_removed_or_recreated_segment_file_is_superseded() {
        let dir = std::env::temp_dir().join(format!("lucy_shm_s{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("arm.shm");
        let create = || {
            let file = std::fs::File::create_new(&path).unwrap();
            file.set_len(ShmHeader::size_for(0) as u64).unwrap();
            write_layout_version(&file);
        };
        create();
        let mut link = ShmLink::at(path.to_str().unwrap());
        let shm = link.try_attach().unwrap();
        assert!(!link.superseded(&shm));
        std::fs::remove_file(&path).unwrap();
        assert!(link.superseded(&shm), "removed");
        create();
        assert!(link.superseded(&shm), "recreated while still mapped");
        let current = link.try_attach().unwrap();
        assert!(!link.superseded(&current));
        std::fs::remove_dir_all(&dir).unwrap();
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
            shm_name_with_override("so_arm", Some("3"), Some("/so_arm.robot1"), None),
            "/so_arm.robot1"
        );
        assert_eq!(
            shm_name_with_override("other_node", Some("3"), Some("/so_arm.robot1"), None),
            "/so_arm.robot1"
        );
        // A bare override gets the leading slash.
        assert_eq!(
            shm_name_with_override("so_arm", Some("3"), Some("so_arm.robot2"), None),
            "/so_arm.robot2"
        );
        // Empty override means unset.
        assert_eq!(
            shm_name_with_override("so_arm", Some("3"), Some(""), None),
            "/so_arm.domain3"
        );
        assert_eq!(
            shm_name_with_override("so_arm", Some("3"), None, None),
            "/so_arm.domain3"
        );
    }

    // lucy_ros2_control_hardware's test_shared_memory_channel.cpp (LucyShmName::ShmDirGivesOneFilePerNode)
    // checks the same cases.
    #[cfg(not(windows))]
    #[test]
    fn shm_dir_gives_one_file_per_node() {
        let name = |node, dir| shm_name_with_override(node, Some("3"), Some("/x"), dir);
        assert_eq!(name("arm", Some("/run/so1/shm")), "/run/so1/shm/arm.shm");
        assert_eq!(
            name("/head", Some("/run/so1/shm/")),
            "/run/so1/shm/head.shm"
        );
        assert_ne!(
            name("arm", Some("/run/so1/shm")),
            name("head", Some("/run/so1/shm"))
        );
    }

    // lucy_ros2_control_hardware's test_shared_memory_channel.cpp (LucyShmName::EmptyShmDirCountsAsUnset)
    // checks the same case.
    #[test]
    fn empty_shm_dir_counts_as_unset() {
        // Empty means unset: the override applies again.
        assert_eq!(
            shm_name_with_override("arm", Some("3"), Some("/x"), Some("")),
            "/x"
        );
    }

    // lucy_ros2_control_hardware's test_shared_memory_channel.cpp
    // (LucyShmName::WindowsNameHashesTheInstanceDir) checks the same cases.
    #[test]
    fn windows_name_hashes_the_instance_dir() {
        let so1 = r"C:\Users\lucy\AppData\Local\Temp\lucy\so1\shm";
        assert_eq!(windows_name("arm", so1), "/arm.dir7d2967aa71e510a5");
        assert_eq!(
            windows_name("/head", &format!("{so1}\\")),
            "/head.dir7d2967aa71e510a5"
        );
        assert_eq!(
            windows_name("arm", r"C:\Users\lucy\AppData\Local\Temp\lucy\so2\shm"),
            "/arm.dir8fdf1f727c903cb4"
        );
        assert_eq!(
            windows_name("arm", "/run/user/1000/lucy/so1/shm/"),
            "/arm.dir873b8c511223511e"
        );
        // UTF-8 bytes.
        assert_eq!(
            windows_name("arm", r"C:\Users\Zoé\lucy\so1\shm"),
            "/arm.dir4799c8e6185e2351"
        );
        // FNV-1a 64 reference values.
        assert_eq!(windows_name("arm", ""), "/arm.dircbf29ce484222325");
        assert_eq!(windows_name("arm", "a"), "/arm.diraf63dc4c8601ec8c");
    }

    // lucy_ros2_control_hardware's test_shared_memory_channel.cpp (LucyShmName::ShmDirGivesTheWindowsName)
    // checks the same case.
    #[cfg(windows)]
    #[test]
    fn shm_dir_gives_the_windows_name() {
        let name = shm_name_with_override("arm", Some("3"), Some("/x"), Some(r"C:\run\so1\shm"));
        assert_eq!(name, windows_name("arm", r"C:\run\so1\shm"));
    }

    #[cfg(unix)]
    #[test]
    fn a_segment_file_is_attached_by_path() {
        let dir = std::env::temp_dir().join(format!("lucy_shm_{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("arm.shm");
        let mut link = ShmLink {
            name: path.to_str().unwrap().to_string(),
            last_error: String::new(),
        };
        assert!(link.try_attach().is_none(), "no file yet");
        let file = std::fs::File::create_new(&path).unwrap();
        file.set_len(ShmHeader::size_for(0) as u64).unwrap();
        write_layout_version(&file);
        assert!(link.try_attach().is_some());
        std::fs::remove_dir_all(&dir).unwrap();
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
