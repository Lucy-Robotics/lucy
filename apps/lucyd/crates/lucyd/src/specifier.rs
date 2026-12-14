use std::path::Path;

use thiserror::Error;

pub struct Specifiers<'a> {
    pub instance: Option<&'a str>,
    pub name: &'a str,
    pub module_dir: &'a Path,
    pub workspace: &'a Path,
    pub runtime: &'a Path,
}

#[derive(Debug, Error, PartialEq, Eq)]
pub enum SpecifierError {
    #[error("`%i` in `{0}`: only a template unit (name ending in @) has an instance")]
    NoInstance(String),
    #[error("unknown specifier `%{1}` in `{0}`")]
    Unknown(String, char),
    #[error("`{0}` ends with a lone `%`")]
    Dangling(String),
}

impl Specifiers<'_> {
    pub fn expand(&self, text: &str) -> Result<String, SpecifierError> {
        let mut out = String::with_capacity(text.len());
        let mut chars = text.chars();
        while let Some(c) = chars.next() {
            if c != '%' {
                out.push(c);
                continue;
            }
            match chars.next() {
                Some('%') => out.push('%'),
                Some('i') => out.push_str(
                    self.instance
                        .ok_or_else(|| SpecifierError::NoInstance(text.to_string()))?,
                ),
                Some('n') => out.push_str(self.name),
                Some('m') => out.push_str(&path_text(self.module_dir)),
                Some('w') => out.push_str(&path_text(self.workspace)),
                Some('t') => out.push_str(&path_text(self.runtime)),
                Some(other) => return Err(SpecifierError::Unknown(text.to_string(), other)),
                None => return Err(SpecifierError::Dangling(text.to_string())),
            }
        }
        Ok(out)
    }
}

fn path_text(path: &Path) -> String {
    path.to_string_lossy().replace('\\', "/")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn specifiers(instance: Option<&str>) -> Specifiers<'_> {
        Specifiers {
            instance,
            name: "core.rsp@arm",
            module_dir: Path::new("/ws/core"),
            workspace: Path::new("/ws"),
            runtime: Path::new("/ws/.lucy/run"),
        }
    }

    #[test]
    fn every_specifier_expands() {
        let text = specifiers(Some("arm"))
            .expand("%w|%m|%t|%i|%n|100%%")
            .unwrap();
        assert_eq!(text, "/ws|/ws/core|/ws/.lucy/run|arm|core.rsp@arm|100%");
    }

    #[test]
    fn instance_specifier_needs_a_template() {
        assert_eq!(
            specifiers(None).expand("%t/%i/robot.urdf"),
            Err(SpecifierError::NoInstance("%t/%i/robot.urdf".into()))
        );
    }

    #[test]
    fn unknown_and_dangling_specifiers_are_errors() {
        assert!(matches!(
            specifiers(None).expand("%q"),
            Err(SpecifierError::Unknown(_, 'q'))
        ));
        assert!(matches!(
            specifiers(None).expand("50%"),
            Err(SpecifierError::Dangling(_))
        ));
    }
}
