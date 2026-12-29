use std::path::{Path, PathBuf};
use std::{fs, io};

use serde::{Deserialize, Serialize};

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq, Eq)]
pub struct LastRobot {
    pub backend: String,
    pub robot: String,
}

pub fn file(workspace: &str) -> PathBuf {
    Path::new(workspace).join(".lucy").join("tui.json")
}

pub fn load(path: &Path) -> io::Result<Option<LastRobot>> {
    match fs::read_to_string(path) {
        Ok(text) => Ok(Some(serde_json::from_str(&text)?)),
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(error) => Err(error),
    }
}

pub fn save(path: &Path, last: &LastRobot) -> io::Result<()> {
    fs::write(path, serde_json::to_string_pretty(last)? + "\n")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_last_robot_is_read_back_and_none_is_no_error() {
        let path = std::env::temp_dir().join(format!("lucy-tui-{}.json", std::process::id()));
        assert_eq!(load(&path).unwrap(), None);
        let last = LastRobot {
            backend: "lucy.emulator@".into(),
            robot: "inmoov_urdf".into(),
        };
        save(&path, &last).unwrap();
        assert_eq!(load(&path).unwrap(), Some(last));
        fs::write(&path, "{").unwrap();
        assert!(load(&path).is_err());
        fs::remove_file(&path).unwrap();
    }
}
