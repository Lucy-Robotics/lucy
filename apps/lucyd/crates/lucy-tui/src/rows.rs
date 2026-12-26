use std::collections::BTreeSet;

use lucyd_proto::{ModuleInfo, UnitSummary};

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Row<'a> {
    Module {
        module: &'a ModuleInfo,
        expanded: bool,
    },
    Unit {
        unit: &'a UnitSummary,
    },
}

impl Row<'_> {
    pub fn unit(&self) -> Option<&UnitSummary> {
        match self {
            Row::Unit { unit } => Some(unit),
            Row::Module { .. } => None,
        }
    }
}

pub fn shown(module: &ModuleInfo) -> impl Iterator<Item = &UnitSummary> {
    module
        .units
        .iter()
        .filter(|unit| unit.unavailable.is_none())
}

pub fn rows<'a>(modules: &'a [ModuleInfo], expanded: &BTreeSet<String>) -> Vec<Row<'a>> {
    let mut rows = Vec::new();
    for module in modules {
        if shown(module).next().is_none() {
            continue;
        }
        let open = expanded.contains(&module.id);
        rows.push(Row::Module {
            module,
            expanded: open,
        });
        if open {
            rows.extend(shown(module).map(|unit| Row::Unit { unit }));
        }
    }
    rows
}

#[cfg(test)]
mod tests {
    use super::*;
    use lucyd_proto::{ActiveState, UnitKind};

    fn module(id: &str, units: &[&str]) -> ModuleInfo {
        ModuleInfo {
            id: id.into(),
            name: None,
            module_type: "core".into(),
            path: id.into(),
            units: units
                .iter()
                .map(|name| UnitSummary {
                    name: (*name).into(),
                    module: id.into(),
                    kind: UnitKind::Service,
                    state: ActiveState::Inactive,
                    template: false,
                    instance_of: None,
                    job: None,
                    description: None,
                    unavailable: None,
                    tags: vec![],
                    arg_module_type: None,
                })
                .collect(),
        }
    }

    fn names(modules: &[ModuleInfo], expanded: &BTreeSet<String>) -> Vec<String> {
        rows(modules, expanded)
            .iter()
            .map(|row| match row {
                Row::Module { module, .. } => module.id.clone(),
                Row::Unit { unit } => unit.name.clone(),
            })
            .collect()
    }

    #[test]
    fn collapsed_modules_hide_their_units() {
        let modules = vec![
            module("core", &["core.a", "core.b"]),
            module("addon", &["addon.c"]),
        ];
        let expanded = BTreeSet::from(["addon".to_string()]);
        assert_eq!(names(&modules, &expanded), ["core", "addon", "addon.c"]);
    }

    #[test]
    fn modules_without_units_to_show_are_left_out() {
        let mut lucy = module("lucy", &["lucy.simulation@"]);
        lucy.units[0].unavailable = Some("needs module `gazebo`".into());
        let modules = vec![module("robot", &[]), lucy, module("core", &["core.a"])];
        let expanded = BTreeSet::from(["core".to_string(), "lucy".to_string()]);
        assert_eq!(names(&modules, &expanded), ["core", "core.a"]);
    }
}
