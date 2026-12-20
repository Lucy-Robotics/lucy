use std::path::Path;

use thiserror::Error;

pub struct Specifiers<'a> {
    pub instance: Option<&'a str>,
    /// Main argument of the instance (`%a`): falls back to the instance when unset.
    pub argument: Option<&'a str>,
    /// First TCP port allocated by lucyd for the instance (`%p`).
    pub port: Option<u16>,
    pub name: &'a str,
    pub module_dir: &'a Path,
    pub workspace: &'a Path,
    pub runtime: &'a Path,
}

#[derive(Debug, Error, PartialEq, Eq)]
pub enum SpecifierError {
    #[error("`%{1}` in `{0}`: only a template unit (name ending in @) has an instance")]
    NoInstance(String, char),
    #[error("`%p` in `{0}`: the instance has no allocated tcp port")]
    NoPort(String),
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
                        .ok_or_else(|| SpecifierError::NoInstance(text.to_string(), 'i'))?,
                ),
                Some('a') => out.push_str(
                    self.argument
                        .or(self.instance)
                        .ok_or_else(|| SpecifierError::NoInstance(text.to_string(), 'a'))?,
                ),
                Some('p') => {
                    let port = self
                        .port
                        .ok_or_else(|| SpecifierError::NoPort(text.to_string()))?;
                    out.push_str(&port.to_string());
                }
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
        specifiers_with_arg(instance, None)
    }

    fn specifiers_with_arg<'a>(
        instance: Option<&'a str>,
        argument: Option<&'a str>,
    ) -> Specifiers<'a> {
        Specifiers {
            instance,
            argument,
            port: None,
            name: "core.rsp@arm",
            module_dir: Path::new("/ws/core"),
            workspace: Path::new("/ws"),
            runtime: Path::new("/ws/.lucy/run"),
        }
    }

    #[test]
    fn port_specifier_needs_an_allocated_port() {
        assert_eq!(
            specifiers(Some("arm")).expand("127.0.0.1:%p"),
            Err(SpecifierError::NoPort("127.0.0.1:%p".into()))
        );
        let mut with_port = specifiers(Some("arm"));
        with_port.port = Some(21042);
        assert_eq!(with_port.expand("127.0.0.1:%p").unwrap(), "127.0.0.1:21042");
    }

    #[test]
    fn every_specifier_expands() {
        let text = specifiers(Some("arm"))
            .expand("%w|%m|%t|%i|%a|%n|100%%")
            .unwrap();
        assert_eq!(text, "/ws|/ws/core|/ws/.lucy/run|arm|arm|core.rsp@arm|100%");
    }

    #[test]
    fn argument_specifier_defaults_to_the_instance() {
        let text = specifiers(Some("arm"))
            .expand("%w/modules/robots/%a")
            .unwrap();
        assert_eq!(text, "/ws/modules/robots/arm");
    }

    #[test]
    fn argument_specifier_uses_the_explicit_argument() {
        let text = specifiers_with_arg(Some("arm"), Some("so_arm101_urdf"))
            .expand("%w/modules/robots/%a")
            .unwrap();
        assert_eq!(text, "/ws/modules/robots/so_arm101_urdf");
    }

    #[test]
    fn instance_specifier_needs_a_template() {
        assert_eq!(
            specifiers(None).expand("%t/%i/robot.urdf"),
            Err(SpecifierError::NoInstance("%t/%i/robot.urdf".into(), 'i'))
        );
        assert_eq!(
            specifiers(None).expand("%t/%a/robot.urdf"),
            Err(SpecifierError::NoInstance("%t/%a/robot.urdf".into(), 'a'))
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
