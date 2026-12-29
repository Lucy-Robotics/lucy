use std::collections::BTreeMap;

use super::Engine;
use crate::claim::Claim;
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
        let mut conflicts: BTreeMap<&Claim, &String> = BTreeMap::new();
        for (key, runtime) in &self.units {
            let other = &runtime.def.name;
            if members.contains_key(key)
                || other.instance.as_deref() != Some(instance)
                || !self.is_live(key, runtime)
            {
                continue;
            }
            let mut theirs = None;
            for claim in self.registry.exclusive_claims(other) {
                let Some((claim, member)) = claimed.get_key_value(&claim) else {
                    continue;
                };
                let theirs = theirs
                    .get_or_insert_with(|| self.registry.members_of(other).unwrap_or_default());
                if !theirs.contains_key(*member) {
                    conflicts.entry(claim).or_insert(key);
                }
            }
        }
        match conflicts.first_key_value() {
            Some((claim, key)) => Err(format!(
                "{key} runs in instance `{instance}` and {claim} is exclusive: stop it first"
            )),
            None => Ok(()),
        }
    }
}
