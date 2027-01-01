use std::collections::BTreeMap;

use lucyd_proto::{JobKind, UnitKind};

use super::Engine;
use crate::claim::Claim;
use crate::fsm::State;
use crate::name::UnitName;

impl Engine {
    pub(super) fn check_exclusive_claims(
        &self,
        name: &UnitName,
        instance: &str,
    ) -> Result<(), String> {
        let members = self.registry.members_of(name).map_err(|e| e.to_string())?;
        let claimed: BTreeMap<Claim, &String> = members
            .iter()
            .flat_map(|(key, unit)| {
                self.registry
                    .exclusive_claims(unit)
                    .into_iter()
                    .map(move |claim| (claim, key))
            })
            .collect();
        if claimed.is_empty() {
            return Ok(());
        }
        let mut conflicts: BTreeMap<&Claim, (&String, bool)> = BTreeMap::new();
        for (key, runtime) in &self.units {
            let other = &runtime.def.name;
            if members.contains_key(key) || other.instance.as_deref() != Some(instance) {
                continue;
            }
            let is_live = self.is_live(key, runtime);
            let has_failed = matches!(runtime.state, State::Failed { .. });
            let mut theirs = None;
            for claim in self.registry.exclusive_claims(other) {
                let Some((claim, member)) = claimed.get_key_value(&claim) else {
                    continue;
                };
                let theirs = theirs
                    .get_or_insert_with(|| self.registry.members_of(other).unwrap_or_default());
                if theirs.contains_key(*member) {
                    continue;
                }
                let mut only_theirs = theirs.keys().filter(|unit| !members.contains_key(*unit));
                // A robot that failed leaves the rest of its programs running.
                let runs = is_live
                    || only_theirs.clone().any(|unit| {
                        self.is_up(unit)
                            && !self.is_finished_oneshot(unit)
                            && !self.is_stopping(unit)
                            && (has_failed || self.requires_other_than(unit, &members))
                    });
                if runs || only_theirs.any(|unit| self.is_stopping(unit)) {
                    conflicts.entry(claim).or_insert((key, runs));
                }
            }
        }
        match conflicts.first_key_value() {
            Some((claim, (key, true))) => Err(format!(
                "{key} runs in instance `{instance}` and {claim} is exclusive: stop it first"
            )),
            Some((claim, (key, false))) => Err(format!(
                "{key} still stops in instance `{instance}` and {claim} is exclusive: try again in a moment"
            )),
            None => Ok(()),
        }
    }

    fn is_finished_oneshot(&self, key: &str) -> bool {
        self.units
            .get(key)
            .is_some_and(|unit| unit.def.kind == UnitKind::Oneshot && unit.state == State::Active)
    }

    fn requires_other_than(&self, key: &str, members: &BTreeMap<String, UnitName>) -> bool {
        self.units.get(key).is_some_and(|unit| {
            let mut required = unit.def.requires.iter();
            required.any(|required| !members.contains_key(&required.to_string()))
        })
    }

    /// A target is down before the processes it started.
    fn is_stopping(&self, key: &str) -> bool {
        self.units.get(key).is_some_and(|unit| {
            let asked = self
                .scheduler
                .job(key)
                .is_some_and(|job| job.kind == JobKind::Stop);
            matches!(unit.state, State::Deactivating { .. }) || asked && !unit.state.is_down()
        })
    }
}
