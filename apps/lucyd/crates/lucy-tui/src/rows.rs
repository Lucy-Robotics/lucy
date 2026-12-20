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

pub fn rows<'a>(modules: &'a [ModuleInfo], expanded: &BTreeSet<String>) -> Vec<Row<'a>> {
    let mut rows = Vec::new();
    for module in modules {
        let open = expanded.contains(&module.id);
        rows.push(Row::Module {
            module,
            expanded: open,
        });
        if open {
            rows.extend(module.units.iter().map(|unit| Row::Unit { unit }));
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

    #[test]
    fn collapsed_modules_hide_their_units() {
        let modules = vec![
            module("core", &["core.a", "core.b"]),
            module("addon", &["addon.c"]),
        ];
        let expanded = BTreeSet::from(["addon".to_string()]);
        let names: Vec<String> = rows(&modules, &expanded)
            .iter()
            .map(|row| match row {
                Row::Module { module, .. } => module.id.clone(),
                Row::Unit { unit } => unit.name.clone(),
            })
            .collect();
        assert_eq!(names, ["core", "addon", "addon.c"]);
    }
}
