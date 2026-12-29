use anyhow::{bail, Result};

/// The robot named by `wanted`, else the only running one; `None` when nothing runs.
pub fn choose(running: &[String], wanted: Option<String>) -> Result<Option<String>> {
    match (wanted, running) {
        (Some(name), _) if running.contains(&name) => Ok(Some(name)),
        (Some(name), _) => bail!(
            "no running robot `{name}` (running: {})",
            running.join(", ")
        ),
        (None, []) => Ok(None),
        (None, [only]) => Ok(Some(only.clone())),
        (None, _) => bail!("several robots run, name one: {}", running.join(", ")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn names(items: &[&str]) -> Vec<String> {
        items.iter().map(|item| item.to_string()).collect()
    }

    #[test]
    fn the_only_robot_needs_no_name() {
        assert_eq!(choose(&names(&["arm"]), None).unwrap().unwrap(), "arm");
        assert_eq!(choose(&[], None).unwrap(), None);
    }

    #[test]
    fn several_robots_need_a_name_that_runs() {
        let running = names(&["arm", "car"]);
        assert!(choose(&running, None).is_err());
        assert!(choose(&running, Some("nope".into())).is_err());
        assert_eq!(
            choose(&running, Some("car".into())).unwrap().unwrap(),
            "car"
        );
    }
}
