use std::path::{Path, PathBuf};
use std::{fs, io};

/// While this file exists, Gazebo opens no window (modules/backends/gazebo/scripts/window.sh).
pub fn file(workspace: &str) -> PathBuf {
    Path::new(workspace).join(".lucy").join("headless")
}

pub fn save(path: &Path, headless: bool) -> io::Result<()> {
    if headless {
        return fs::write(path, "");
    }
    match fs::remove_file(path) {
        Err(error) if error.kind() != io::ErrorKind::NotFound => Err(error),
        _ => Ok(()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_choice_is_a_file_and_can_be_made_twice() {
        let path = std::env::temp_dir().join(format!("lucy-headless-{}", std::process::id()));
        for headless in [false, true, true, false, false] {
            save(&path, headless).unwrap();
            assert_eq!(path.exists(), headless);
        }
    }
}
