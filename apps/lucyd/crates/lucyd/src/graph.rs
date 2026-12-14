use std::collections::{BTreeMap, BTreeSet, VecDeque};

use thiserror::Error;

use crate::name::UnitName;
use crate::unit::{UnitDef, UnitError};

#[derive(Debug, Error, PartialEq, Eq)]
pub enum GraphError {
    #[error(transparent)]
    Unit(#[from] UnitError),
    #[error("ordering cycle between {}", .0.join(", "))]
    Cycle(Vec<String>),
}

pub fn closure(
    roots: &[UnitName],
    mut instantiate: impl FnMut(&UnitName) -> Result<UnitDef, UnitError>,
) -> Result<BTreeMap<String, UnitDef>, UnitError> {
    let mut found = BTreeMap::new();
    let mut queue: VecDeque<UnitName> = roots.iter().cloned().collect();
    while let Some(name) = queue.pop_front() {
        let key = name.to_string();
        if found.contains_key(&key) {
            continue;
        }
        let def = instantiate(&name)?;
        queue.extend(def.requires.iter().chain(&def.wants).cloned());
        found.insert(key, def);
    }
    Ok(found)
}

pub fn predecessors<'a>(
    defs: impl IntoIterator<Item = &'a UnitDef>,
) -> BTreeMap<String, BTreeSet<String>> {
    let mut map: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    for def in defs {
        let name = def.name.to_string();
        for earlier in &def.after {
            map.entry(name.clone())
                .or_default()
                .insert(earlier.to_string());
        }
        for later in &def.before {
            map.entry(later.to_string())
                .or_default()
                .insert(name.clone());
        }
    }
    map
}

pub fn start_order(defs: &BTreeMap<String, UnitDef>) -> Result<Vec<String>, GraphError> {
    let before = predecessors(defs.values());
    let mut waiting: BTreeMap<&str, usize> = defs
        .keys()
        .map(|name| {
            let count = before.get(name).map_or(0, |set| {
                set.iter().filter(|p| defs.contains_key(*p)).count()
            });
            (name.as_str(), count)
        })
        .collect();
    let mut ready: VecDeque<&str> = waiting
        .iter()
        .filter(|(_, count)| **count == 0)
        .map(|(name, _)| *name)
        .collect();
    let mut order = Vec::with_capacity(defs.len());
    while let Some(name) = ready.pop_front() {
        order.push(name.to_string());
        waiting.remove(name);
        for (other, count) in waiting.iter_mut() {
            if before.get(*other).is_some_and(|set| set.contains(name)) {
                *count -= 1;
                if *count == 0 {
                    ready.push_back(other);
                }
            }
        }
    }
    if waiting.is_empty() {
        Ok(order)
    } else {
        Err(GraphError::Cycle(
            waiting.keys().map(|name| name.to_string()).collect(),
        ))
    }
}

#[derive(Debug, Default, PartialEq, Eq)]
pub struct Dependents {
    pub required_by: Vec<String>,
    pub wanted_by: Vec<String>,
}

pub fn dependents<'a>(name: &UnitName, defs: impl IntoIterator<Item = &'a UnitDef>) -> Dependents {
    let mut found = Dependents::default();
    for def in defs {
        if def.requires.contains(name) {
            found.required_by.push(def.name.to_string());
        }
        if def.wants.contains(name) {
            found.wanted_by.push(def.name.to_string());
        }
    }
    found
}

#[cfg(test)]
mod tests {
    use lucyd_proto::UnitKind::Service;

    use super::*;
    use crate::testing::{unit, UnitBuilder};

    fn by_name(units: Vec<UnitBuilder>) -> BTreeMap<String, UnitDef> {
        units
            .into_iter()
            .map(|builder| {
                let def = builder.build();
                (def.name.to_string(), def)
            })
            .collect()
    }

    #[test]
    fn closure_follows_requires_transitively() {
        let units = by_name(vec![
            unit("m.top", Service).requires(&["m.mid"]),
            unit("m.mid", Service).requires(&["m.low"]),
            unit("m.low", Service),
            unit("m.other", Service),
        ]);
        let found = closure(&[UnitName::parse("m.top").unwrap()], |name| {
            Ok(units[&name.to_string()].clone())
        })
        .unwrap();
        assert_eq!(
            found.keys().collect::<Vec<_>>(),
            ["m.low", "m.mid", "m.top"]
        );
    }

    #[test]
    fn after_and_before_both_order_the_start() {
        let units = by_name(vec![
            unit("m.rsp", Service),
            unit("m.jsp", Service).after(&["m.rsp"]),
            unit("m.xacro", Service).before(&["m.rsp"]),
        ]);
        assert_eq!(start_order(&units).unwrap(), ["m.xacro", "m.rsp", "m.jsp"]);
    }

    #[test]
    fn ordering_cycle_is_reported_with_its_members() {
        let units = by_name(vec![
            unit("m.a", Service).after(&["m.b"]),
            unit("m.b", Service).after(&["m.a"]),
            unit("m.c", Service),
        ]);
        assert_eq!(
            start_order(&units),
            Err(GraphError::Cycle(vec!["m.a".into(), "m.b".into()]))
        );
    }

    #[test]
    fn ordering_on_units_outside_the_set_is_ignored() {
        let units = by_name(vec![unit("m.a", Service).after(&["m.elsewhere"])]);
        assert_eq!(start_order(&units).unwrap(), ["m.a"]);
    }

    #[test]
    fn dependents_lists_reverse_requires() {
        let units = by_name(vec![
            unit("m.a", Service).requires(&["m.base"]),
            unit("m.b", Service),
        ]);
        let found = dependents(&UnitName::parse("m.base").unwrap(), units.values());
        assert_eq!(found.required_by, ["m.a"]);
        assert!(found.wanted_by.is_empty());
    }
}
