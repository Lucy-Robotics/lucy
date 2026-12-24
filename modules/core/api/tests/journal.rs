mod support;

use std::fs;
use std::path::Path;
use std::time::Duration;

use axum::http::{HeaderMap, HeaderValue};
use lucy_api::journal::{Caller, Journal, MAX_BYTES, default_path};
use support::{journal_folder, journal_lines};

fn caller() -> Caller {
    Caller {
        client: "lucy_api_1".into(),
        address: "192.168.1.20".into(),
    }
}

#[test]
fn each_action_is_one_line_with_who_what_and_why_it_failed() {
    let folder = journal_folder("lines");
    let path = folder.join("journal").join("api.jsonl");
    let journal = Journal::default();
    journal.open(path.clone());
    journal.record(&caller(), "acquire", "", "");
    journal.record(&caller(), "call", "/lucy/restart", "line one\nline two");
    let lines = journal_lines(&path, |lines| lines.len() >= 2);
    assert_eq!(lines.len(), 2);
    assert_eq!(lines[0]["action"], "acquire");
    assert_eq!(lines[0]["client"], "lucy_api_1");
    assert_eq!(lines[0]["address"], "192.168.1.20");
    assert!(lines[0]["at_ms"].as_u64().unwrap() > 1_700_000_000_000);
    assert_eq!(lines[1]["target"], "/lucy/restart");
    assert_eq!(lines[1]["error"], "line one\nline two");
    fs::remove_dir_all(folder).unwrap();
}

#[test]
fn a_full_journal_keeps_one_older_file() {
    let folder = journal_folder("rotation");
    let path = folder.join("api.jsonl");
    let older = folder.join("api.jsonl.1");
    fs::create_dir_all(&folder).unwrap();
    fs::write(&older, "oldest").unwrap();
    fs::write(&path, vec![b'x'; MAX_BYTES as usize]).unwrap();
    let journal = Journal::default();
    journal.open(path.clone());
    journal.record(&caller(), "acquire", "", "");
    assert_eq!(journal_lines(&path, |lines| !lines.is_empty()).len(), 1);
    assert_eq!(fs::metadata(&older).unwrap().len(), MAX_BYTES);
    assert_eq!(fs::read_dir(&folder).unwrap().count(), 2);
    fs::remove_dir_all(folder).unwrap();
}

#[test]
fn writing_resumes_once_the_folder_becomes_writable() {
    let folder = journal_folder("blocked");
    fs::create_dir_all(&folder).unwrap();
    let blocked = folder.join("journal");
    fs::write(&blocked, "a file where the folder should be").unwrap();
    let path = blocked.join("api.jsonl");
    let journal = Journal::default();
    journal.open(path.clone());
    journal.record(&caller(), "lost", "", "");
    std::thread::sleep(Duration::from_millis(200));
    fs::remove_file(&blocked).unwrap();
    journal.record(&caller(), "kept", "", "");
    assert_eq!(
        journal_lines(&path, |lines| !lines.is_empty())
            .last()
            .unwrap()["action"],
        "kept"
    );
    fs::remove_dir_all(folder).unwrap();
}

#[test]
fn the_address_is_the_one_the_nearest_proxy_added() {
    let mut headers = HeaderMap::new();
    assert_eq!(Caller::new("a", &headers).address, "local");
    headers.append("x-forwarded-for", HeaderValue::from_static("1.1.1.1"));
    headers.append(
        "x-forwarded-for",
        HeaderValue::from_static("2.2.2.2, ::ffff:192.168.1.20"),
    );
    assert_eq!(Caller::new("a", &headers).address, "192.168.1.20");
}

#[test]
fn the_file_sits_in_the_lucy_data_folder() {
    let home = std::env::temp_dir();
    let file = Path::new("journal").join("domain_0.jsonl");
    let path = |name: &'static str, value: String| {
        default_path(move |asked| (asked == name).then(|| value.clone()), &home)
    };
    let shared = home.join(".local").join("share").join("lucy").join(&file);
    assert_eq!(default_path(|_| None, &home), shared);
    assert_eq!(path("LUCY_DATA_DIR", " ".into()), shared);
    assert_eq!(path("XDG_DATA_HOME", "relative".into()), shared);
    assert_eq!(
        path("LUCY_DATA_DIR", "~/data".into()),
        home.join("data").join(&file)
    );
    let xdg = home.join("xdg");
    assert_eq!(
        path("XDG_DATA_HOME", xdg.display().to_string()),
        xdg.join("lucy").join(&file)
    );
}

#[test]
fn each_robot_has_its_own_file() {
    let file = |set: &[(&str, &str)]| {
        let value = |asked: &str| {
            let found = set.iter().find(|(name, _)| *name == asked);
            found.map(|(_, value)| (*value).to_owned())
        };
        let path = default_path(value, Path::new("home"));
        path.file_name().unwrap().to_str().unwrap().to_owned()
    };
    let instance = ("LUCY_INSTANCE", "so_arm101_urdf");
    assert_eq!(file(&[instance]), "so_arm101_urdf.jsonl");
    assert_eq!(
        file(&[instance, ("ROS_DOMAIN_ID", "3")]),
        "so_arm101_urdf.jsonl"
    );
    assert_eq!(file(&[("ROS_DOMAIN_ID", "3")]), "domain_3.jsonl");
    assert_eq!(
        file(&[("LUCY_INSTANCE", ""), ("ROS_DOMAIN_ID", "")]),
        "domain_0.jsonl"
    );
}
