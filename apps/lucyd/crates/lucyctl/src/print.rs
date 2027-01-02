use std::path::Path;

use lucyd_proto::{DepNode, ModuleInfo, UnitDetail, UnitSummary};

pub fn modules(modules: &[ModuleInfo]) {
    for module in modules {
        println!("{} ({}, {})", module.id, module.module_type, module.path);
        for unit in &module.units {
            println!("  {}", summary_line(unit));
        }
    }
}

pub fn summary_line(unit: &UnitSummary) -> String {
    let state = if let Some(reason) = &unit.unavailable {
        format!("unavailable: {reason}")
    } else if unit.template {
        "template".to_string()
    } else {
        unit.state.to_string()
    };
    let job = unit.job.map(|job| format!(" [{job}]")).unwrap_or_default();
    let indent = if unit.instance_of.is_some() { "  " } else { "" };
    format!("{indent}{:<40} {:<8} {state}{job}", unit.name, unit.kind)
}

pub fn detail(unit: &UnitDetail) {
    println!("{}", summary_line(&unit.summary));
    if let Some(description) = &unit.summary.description {
        println!("  {description}");
    }
    field("exec", &unit.exec.join(" "));
    if let Some(cwd) = &unit.cwd {
        field("cwd", cwd);
    }
    if let Some(pid) = unit.pid {
        field("pid", &pid.to_string());
    }
    if let Some(code) = unit.exit_code {
        field("exit code", &code.to_string());
    }
    if let Some(reason) = &unit.reason {
        field("reason", reason);
    }
    if let Some(timer) = &unit.timer {
        for (label, value) in timer.fields(now_ms()) {
            field(label, &value);
        }
    }
    let deps = &unit.dependencies;
    for (label, names) in [
        ("requires", &deps.requires),
        ("wants", &deps.wants),
        ("after", &deps.after),
        ("before", &deps.before),
        ("required by", &deps.required_by),
        ("wanted by", &deps.wanted_by),
    ] {
        if !names.is_empty() {
            field(label, &names.join(", "));
        }
    }
    let printed = unit.printed();
    if !printed.is_empty() {
        println!();
        for line in printed {
            println!("  {line}");
        }
    }
}

pub fn tree(node: &DepNode) {
    print_node(node, "", true, true);
}

fn print_node(node: &DepNode, prefix: &str, last: bool, root: bool) {
    let branch = match (root, last) {
        (true, _) => "",
        (false, true) => "└─ ",
        (false, false) => "├─ ",
    };
    let relation = node
        .relation
        .map(|relation| format!(" ({relation})"))
        .unwrap_or_default();
    let repeated = if node.repeated { " …" } else { "" };
    println!(
        "{prefix}{branch}{} {}{relation}{repeated}",
        node.name, node.state
    );
    let child_prefix = match (root, last) {
        (true, _) => String::new(),
        (false, true) => format!("{prefix}   "),
        (false, false) => format!("{prefix}│  "),
    };
    for (index, child) in node.children.iter().enumerate() {
        print_node(
            child,
            &child_prefix,
            index + 1 == node.children.len(),
            false,
        );
    }
}

fn now_ms() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_millis() as u64)
}

fn field(label: &str, value: &str) {
    println!("  {label:<12} {value}");
}

pub fn ros_exports(zenoh_config: &Path) -> String {
    let quoted = zenoh_config.display().to_string().replace('\'', r"'\''");
    // LUCY_RMW: Pixi sets RMW_IMPLEMENTATION again on macOS, from this one when it is there.
    format!(
        "export RMW_IMPLEMENTATION=rmw_zenoh_cpp\nexport LUCY_RMW=rmw_zenoh_cpp\n\
         export ZENOH_SESSION_CONFIG_URI='{quoted}'\n"
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exports_survive_a_quote_and_a_space_in_the_path() {
        let exports = ros_exports(Path::new("/it's here/zenoh_client.json"));
        assert!(exports.ends_with("URI='/it'\\''s here/zenoh_client.json'\n"));
    }
}
