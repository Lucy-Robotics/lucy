use std::collections::BTreeMap;
use std::ffi::OsString;
use std::path::{Path, PathBuf};

const DEFAULT_PATHEXT: &str = ".COM;.EXE;.BAT;.CMD";

pub fn resolve(program: &str, unit_env: &BTreeMap<String, String>) -> PathBuf {
    if !cfg!(windows) {
        return PathBuf::from(program);
    }
    let variable = |name: &str| -> Option<OsString> {
        unit_env
            .iter()
            .find(|(key, _)| key.eq_ignore_ascii_case(name))
            .map(|(_, value)| value.into())
            .or_else(|| std::env::var_os(name))
    };
    let directories: Vec<PathBuf> = variable("PATH")
        .map(|path| std::env::split_paths(&path).collect())
        .unwrap_or_default();
    let extensions = variable("PATHEXT")
        .and_then(|text| text.into_string().ok())
        .unwrap_or_else(|| DEFAULT_PATHEXT.into());
    find(program, &directories, &extensions).unwrap_or_else(|| PathBuf::from(program))
}

fn find(program: &str, directories: &[PathBuf], extensions: &str) -> Option<PathBuf> {
    let is_bare_name =
        !program.contains(['/', '\\', ':']) && Path::new(program).extension().is_none();
    if !is_bare_name {
        return None;
    }
    directories
        .iter()
        .flat_map(|dir| {
            extensions
                .split(';')
                .filter(|extension| !extension.is_empty())
                .map(move |extension| dir.join(format!("{program}{extension}")))
        })
        .find(|candidate| candidate.is_file())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn directory_with(files: &[&str]) -> tempfile::TempDir {
        let dir = tempfile::tempdir().unwrap();
        for file in files {
            std::fs::write(dir.path().join(file), "").unwrap();
        }
        dir
    }

    #[test]
    fn a_cmd_script_is_found_and_its_extensionless_twin_is_skipped() {
        let dir = directory_with(&["yarn", "yarn.cmd"]);
        let found = find("yarn", &[dir.path().into()], ".exe;.cmd");
        assert_eq!(found, Some(dir.path().join("yarn.cmd")));
    }

    #[test]
    fn the_first_directory_wins_whatever_the_extension() {
        let first = directory_with(&["ros2.cmd"]);
        let second = directory_with(&["ros2.exe"]);
        let found = find(
            "ros2",
            &[first.path().into(), second.path().into()],
            ".exe;.cmd",
        );
        assert_eq!(found, Some(first.path().join("ros2.cmd")));
    }

    #[test]
    fn a_path_or_a_name_with_an_extension_is_left_as_written() {
        let dir = directory_with(&["tool.cmd", "tool.exe.cmd"]);
        for program in ["C:/bin/tool", "bin\\tool", "tool.exe"] {
            assert_eq!(find(program, &[dir.path().into()], ".cmd"), None);
        }
    }
}
