use std::collections::BTreeSet;

use lucyd_proto::UnitKind;

use crate::fsm::State;
use crate::scheduler::{Status, World};

pub fn running_dependents(root: &str, world: &World) -> BTreeSet<String> {
    dependents(root, world, |status| !status.state.is_down())
}

/// Targets are left alone: they run nothing that lost the unit, and going through them
/// would cut the firmware bridges when only robot_state_publisher crashed.
pub fn running_processes_requiring(root: &str, world: &World) -> BTreeSet<String> {
    let mut found = dependents(root, world, |status| {
        !status.state.is_down() && status.def.kind != UnitKind::Target
    });
    found.remove(root);
    found
}

fn dependents(root: &str, world: &World, keep: impl Fn(&Status) -> bool) -> BTreeSet<String> {
    let mut found = BTreeSet::from([root.to_string()]);
    let mut frontier = vec![root.to_string()];
    while let Some(current) = frontier.pop() {
        for (name, status) in world {
            let requires_current = status.def.requires.iter().any(|r| r.to_string() == current);
            if requires_current && keep(status) && found.insert(name.clone()) {
                frontier.push(name.clone());
            }
        }
    }
    found
}

pub fn stop_set(root: &str, world: &World) -> BTreeSet<String> {
    let mut set = running_dependents(root, world);
    if world
        .get(root)
        .is_some_and(|status| status.def.kind == UnitKind::Target)
    {
        let members = members(root, world);
        loop {
            let unneeded: Vec<String> = members
                .iter()
                .filter(|member| !set.contains(*member) && !needed_outside(member, &set, world))
                .cloned()
                .collect();
            if unneeded.is_empty() {
                break;
            }
            set.extend(unneeded);
        }
    }
    set
}

/// What `restart <root>` relaunches: the running dependents of `root` and, for a
/// target, its members that nothing outside the set needs (the same set `stop`
/// takes down). Running members are restarted; oneshots are replayed, so the
/// generated config is rebuilt. Failed members are started again, whether they
/// failed on their own or because a dependency did: restarting the target is how
/// they get retried (the hardware stack once the arm is calibrated). Members other
/// than oneshots left `Inactive` stay down: that is the state `stop` leaves (also
/// when it clears a failure), so they were stopped, or exited cleanly and are done.
pub fn restart_set(root: &str, world: &World) -> BTreeSet<String> {
    stop_set(root, world)
        .into_iter()
        .filter(|name| {
            world.get(name).is_some_and(|status| {
                *status.state != State::Inactive || status.def.kind == UnitKind::Oneshot
            })
        })
        .collect()
}

fn members(root: &str, world: &World) -> BTreeSet<String> {
    let mut found = BTreeSet::new();
    let mut frontier = vec![root.to_string()];
    while let Some(current) = frontier.pop() {
        let Some(status) = world.get(&current) else {
            continue;
        };
        for member in status.def.requires.iter().chain(&status.def.wants) {
            let member = member.to_string();
            if world.contains_key(&member) && found.insert(member.clone()) {
                frontier.push(member);
            }
        }
    }
    found.remove(root);
    found
}

fn needed_outside(member: &str, set: &BTreeSet<String>, world: &World) -> bool {
    world.iter().any(|(name, status)| {
        !set.contains(name)
            && !status.state.is_down()
            && status
                .def
                .requires
                .iter()
                .chain(&status.def.wants)
                .any(|dependency| dependency.to_string() == member)
    })
}
