use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use lucyd_proto::address::catalog_file;
use serde::Deserialize;
use thiserror::Error;

use crate::spec::{ManifestUnits, TagSpec, UnitSpec};

#[derive(Debug, Clone)]
pub struct ModuleManifest {
    pub id: String,
    pub name: Option<String>,
    pub module_type: String,
    /// Written or added by the user of Lucy.
    pub user: bool,
    pub rel_path: String,
    pub dir: PathBuf,
    pub units: BTreeMap<String, UnitSpec>,
    pub tags: BTreeMap<String, TagSpec>,
}

#[derive(Debug, Error)]
pub enum ManifestError {
    #[error("cannot read {path}: {source}")]
    Read {
        path: PathBuf,
        source: std::io::Error,
    },
    #[error("{path} is not valid JSON: {source}")]
    Json {
        path: PathBuf,
        source: serde_json::Error,
    },
    #[error("{path}: {source}")]
    Toml {
        path: PathBuf,
        source: Box<toml::de::Error>,
    },
    #[error("module `{0}` has no `path` in the catalog: run `python installer/gen_modules.py`")]
    NoPath(String),
}

#[derive(Deserialize)]
struct Catalog {
    modules: Vec<CatalogEntry>,
}

#[derive(Deserialize)]
struct CatalogEntry {
    id: String,
    name: Option<String>,
    module_type: String,
    path: Option<String>,
    #[serde(default)]
    user: bool,
}

#[derive(Deserialize)]
struct Installed {
    modules: Vec<String>,
    environment: Option<String>,
    /// The modules of the user, that the catalog does not hold.
    #[serde(default)]
    user: Vec<CatalogEntry>,
}

pub fn installed_file(workspace: &Path) -> PathBuf {
    workspace.join(".lucy").join("installed.json")
}

/// The installed modules, and why those of the user that cannot be read are left out.
pub fn load_modules(workspace: &Path) -> Result<(Vec<ModuleManifest>, Vec<String>), ManifestError> {
    let (modules, installed) = known_modules(workspace)?;
    let mut unreadable = Vec::new();
    let readable = modules
        .into_iter()
        .filter(|entry| installed.as_ref().is_none_or(|ids| ids.contains(&entry.id)))
        .filter_map(|entry| {
            let user = entry.user;
            match load_module(workspace, entry) {
                // A mistake of the user must not stop the modules of Lucy.
                Err(error) if user => {
                    tracing::warn!("skipped a module: {error}");
                    unreadable.push(error.to_string());
                    None
                }
                loaded => Some(loaded),
            }
        })
        .collect::<Result<_, _>>()?;
    Ok((readable, unreadable))
}

/// Modules of the catalog that are not installed, with their folder.
pub fn absent_modules(
    workspace: &Path,
) -> Result<BTreeMap<String, Option<PathBuf>>, ManifestError> {
    let (modules, installed) = known_modules(workspace)?;
    let Some(installed) = installed else {
        return Ok(BTreeMap::new());
    };
    Ok(modules
        .into_iter()
        .filter(|entry| !installed.contains(&entry.id))
        .map(|entry| (entry.id, entry.path.map(|path| workspace.join(path))))
        .collect())
}

pub fn installed_environment(workspace: &Path) -> Result<Option<String>, ManifestError> {
    Ok(read_installed(workspace)?.and_then(|installed| installed.environment))
}

/// The modules of Lucy and of the user, and the ids of the installed ones: None when all are.
fn known_modules(
    workspace: &Path,
) -> Result<(Vec<CatalogEntry>, Option<Vec<String>>), ManifestError> {
    let mut modules = read_json::<Catalog>(&catalog_file(workspace))?.modules;
    let Some(installed) = read_installed(workspace)? else {
        return Ok((modules, None));
    };
    modules.extend(installed.user);
    Ok((modules, Some(installed.modules)))
}

fn read_installed(workspace: &Path) -> Result<Option<Installed>, ManifestError> {
    let path = installed_file(workspace);
    path.is_file().then(|| read_json(&path)).transpose()
}

fn load_module(workspace: &Path, entry: CatalogEntry) -> Result<ModuleManifest, ManifestError> {
    let rel_path = entry
        .path
        .ok_or_else(|| ManifestError::NoPath(entry.id.clone()))?;
    let dir = workspace.join(&rel_path);
    let path = dir.join("module.toml");
    let text = read_text(&path)?;
    let parsed: ManifestUnits = toml::from_str(&text).map_err(|source| ManifestError::Toml {
        path: path.clone(),
        source: Box::new(source),
    })?;
    Ok(ModuleManifest {
        id: entry.id,
        name: entry.name,
        module_type: entry.module_type,
        user: entry.user,
        rel_path,
        dir,
        units: parsed.units,
        tags: parsed.tags,
    })
}

fn read_text(path: &Path) -> Result<String, ManifestError> {
    std::fs::read_to_string(path).map_err(|source| ManifestError::Read {
        path: path.to_path_buf(),
        source,
    })
}

fn read_json<T: for<'de> Deserialize<'de>>(path: &Path) -> Result<T, ManifestError> {
    serde_json::from_str(&read_text(path)?).map_err(|source| ManifestError::Json {
        path: path.to_path_buf(),
        source,
    })
}
