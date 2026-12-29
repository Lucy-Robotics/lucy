use lucyd_proto::UnitKind;

use crate::manifest::ModuleManifest;
use crate::name::UnitName;
use crate::unit::relation;

const INSTANCE: &str = "%i";

struct Want {
    module: String,
    key: String,
    unit: String,
}

pub fn link(modules: &mut [ModuleManifest]) -> Vec<String> {
    let mut wants = Vec::new();
    let mut problems = Vec::new();
    for module in modules.iter() {
        for (key, spec) in &module.units {
            let Ok(source) = UnitName::from_key(&module.id, key) else {
                continue;
            };
            for entry in &spec.wanted_by {
                match want(modules, &source, entry) {
                    Ok(found) => wants.extend(found),
                    Err(problem) => problems.push(format!("{source}: `wanted_by` {problem}")),
                }
            }
        }
    }
    for want in wants {
        let target = modules
            .iter_mut()
            .find(|module| module.id == want.module)
            .and_then(|module| module.units.get_mut(&want.key));
        if let Some(target) = target {
            if !target.wants.contains(&want.unit) {
                target.wants.push(want.unit);
            }
        }
    }
    problems
}

fn want(
    modules: &[ModuleManifest],
    source: &UnitName,
    entry: &str,
) -> Result<Option<Want>, String> {
    let (optional, reference) = relation(entry);
    let target = target_name(reference)?;
    if source.template && !target.template {
        return Err(format!(
            "`{entry}`: a template needs an `@{INSTANCE}` target"
        ));
    }
    let spec = modules
        .iter()
        .find(|module| module.id == target.module)
        .and_then(|module| module.units.get(&target.key()));
    let Some(spec) = spec else {
        return if optional {
            Ok(None)
        } else {
            Err(format!("`{entry}`: no unit `{target}`"))
        };
    };
    if spec.kind != UnitKind::Target {
        return Err(format!("`{entry}`: `{target}` is not a target"));
    }
    let unit = if source.template {
        format!("{}{INSTANCE}", source.template_name())
    } else {
        source.to_string()
    };
    Ok(Some(Want {
        module: target.module.clone(),
        key: target.key(),
        unit,
    }))
}

fn target_name(reference: &str) -> Result<UnitName, String> {
    let malformed =
        || format!("`{reference}`: expected <module>.<unit> or <module>.<unit>@{INSTANCE}");
    let (text, instanced) = match reference.strip_suffix(INSTANCE) {
        Some(head) => (head, true),
        None => (reference, false),
    };
    let name = UnitName::parse(text).map_err(|_| malformed())?;
    if name.template != instanced || name.instance.is_some() {
        return Err(malformed());
    }
    Ok(name)
}
