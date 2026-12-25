use std::fmt;

use thiserror::Error;

#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct UnitName {
    pub module: String,
    pub base: String,
    pub template: bool,
    pub instance: Option<String>,
}

#[derive(Debug, Error, PartialEq, Eq)]
pub enum NameError {
    #[error("`{0}` is not a unit name: expected <module>.<unit>[@<instance>]")]
    Malformed(String),
    #[error("`{0}` holds a character outside [A-Za-z0-9_-]")]
    BadCharacter(String),
    #[error("`{0}` is not an instance name: it holds a character outside [A-Za-z0-9_.+-]")]
    BadInstance(String),
    #[error("`{0}` has an empty argument")]
    EmptyArgument(String),
    #[error(
        "`{0}` is not a safe instance name: no `..`, no leading or trailing `.` (it lands in `%t/%i` paths)"
    )]
    UnsafeInstance(String),
}

/// What a client asks to start: `core.rsp@arm`, or `core.rsp@<arg>:<arg>` where the
/// arguments replace the instance name, which lucyd then works out.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct StartRequest {
    pub name: UnitName,
    pub args: Vec<String>,
}

impl StartRequest {
    pub fn parse(text: &str) -> Result<Self, NameError> {
        let (head, args) = match text.split_once('@') {
            Some((base, args)) if args.contains(':') => (format!("{base}@"), args),
            _ => (text.to_string(), ""),
        };
        let name = UnitName::parse(&head)?;
        let args: Vec<String> = match args {
            "" => vec![],
            args => args.split(':').map(str::to_string).collect(),
        };
        if args.iter().any(String::is_empty) {
            return Err(NameError::EmptyArgument(text.to_string()));
        }
        Ok(StartRequest { name, args })
    }
}

impl UnitName {
    pub fn parse(text: &str) -> Result<Self, NameError> {
        let (module, rest) = text
            .split_once('.')
            .ok_or_else(|| NameError::Malformed(text.to_string()))?;
        let (base, template, instance) = match rest.split_once('@') {
            Some((base, "")) => (base, true, None),
            Some((base, instance)) => (base, true, Some(instance.to_string())),
            None => (rest, false, None),
        };
        if module.is_empty() || base.is_empty() {
            return Err(NameError::Malformed(text.to_string()));
        }
        check_identifier(module)?;
        check_identifier(base)?;
        if let Some(instance) = &instance {
            if !instance
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || "_-.+".contains(c))
            {
                return Err(NameError::BadInstance(instance.clone()));
            }
            // `..` would let `%t/%i` escape the runtime directory.
            if instance.contains("..") || instance.starts_with('.') || instance.ends_with('.') {
                return Err(NameError::UnsafeInstance(instance.clone()));
            }
        }
        Ok(UnitName {
            module: module.to_string(),
            base: base.to_string(),
            template,
            instance,
        })
    }

    pub fn from_key(module: &str, key: &str) -> Result<Self, NameError> {
        let name = Self::parse(&format!("{module}.{key}"))?;
        if name.instance.is_some() {
            return Err(NameError::Malformed(key.to_string()));
        }
        Ok(name)
    }

    pub fn key(&self) -> String {
        if self.template {
            format!("{}@", self.base)
        } else {
            self.base.clone()
        }
    }

    pub fn is_bare_template(&self) -> bool {
        self.template && self.instance.is_none()
    }

    pub fn template_name(&self) -> String {
        format!("{}.{}@", self.module, self.base)
    }

    pub fn with_instance(&self, instance: &str) -> Self {
        UnitName {
            instance: Some(instance.to_string()),
            ..self.clone()
        }
    }
}

impl fmt::Display for UnitName {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}.{}", self.module, self.base)?;
        if self.template {
            write!(f, "@{}", self.instance.as_deref().unwrap_or(""))?;
        }
        Ok(())
    }
}

fn check_identifier(text: &str) -> Result<(), NameError> {
    if text
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
    {
        Ok(())
    } else {
        Err(NameError::BadCharacter(text.to_string()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn plain_unit_has_no_template_marker() {
        let name = UnitName::parse("core.api").unwrap();
        assert_eq!((name.module.as_str(), name.base.as_str()), ("core", "api"));
        assert!(!name.template);
        assert_eq!(name.to_string(), "core.api");
    }

    #[test]
    fn instance_follows_the_at_sign() {
        let name = UnitName::parse("core.rsp@so_arm101_urdf").unwrap();
        assert!(name.template);
        assert_eq!(name.instance.as_deref(), Some("so_arm101_urdf"));
        assert_eq!(name.key(), "rsp@");
        assert_eq!(name.template_name(), "core.rsp@");
        assert_eq!(name.to_string(), "core.rsp@so_arm101_urdf");
    }

    #[test]
    fn bare_template_keeps_its_trailing_at_sign() {
        let name = UnitName::parse("core.rsp@").unwrap();
        assert!(name.is_bare_template());
        assert_eq!(name.to_string(), "core.rsp@");
    }

    #[test]
    fn name_without_module_is_rejected() {
        assert!(matches!(
            UnitName::parse("rsp"),
            Err(NameError::Malformed(_))
        ));
        assert!(matches!(
            UnitName::parse(".rsp"),
            Err(NameError::Malformed(_))
        ));
    }

    #[test]
    fn spaces_and_slashes_are_rejected() {
        assert!(UnitName::parse("core.r sp").is_err());
        assert!(UnitName::parse("core.rsp@a/b").is_err());
    }

    #[test]
    fn manifest_key_cannot_carry_an_instance() {
        assert!(UnitName::from_key("core", "rsp@arm").is_err());
        assert!(UnitName::from_key("core", "rsp@").unwrap().template);
    }

    #[test]
    fn path_traversal_instances_are_rejected() {
        assert!(matches!(
            UnitName::parse("core.rsp@.."),
            Err(NameError::UnsafeInstance(_))
        ));
        assert!(matches!(
            UnitName::parse("core.rsp@a..b"),
            Err(NameError::UnsafeInstance(_))
        ));
        assert!(matches!(
            UnitName::parse("core.rsp@.hidden"),
            Err(NameError::UnsafeInstance(_))
        ));
        assert!(matches!(
            UnitName::parse("core.rsp@trailing."),
            Err(NameError::UnsafeInstance(_))
        ));
        assert!(UnitName::parse("core.rsp@so_arm101-2").is_ok());
    }

    #[test]
    fn an_instance_may_join_two_names_but_never_holds_a_colon() {
        let name = UnitName::parse("core.rsp@left+right").unwrap();
        assert_eq!(name.to_string(), "core.rsp@left+right");
        assert!(UnitName::parse("core.rsp@left:right").is_err());
        assert!(UnitName::parse("core.rsp@..+a").is_err());
    }

    #[test]
    fn a_start_request_splits_its_arguments_from_the_template() {
        let request = StartRequest::parse("lucy.sim@so_arm101_urdf:cube").unwrap();
        assert!(request.name.is_bare_template());
        assert_eq!(request.args, ["so_arm101_urdf", "cube"]);
        let request = StartRequest::parse("lucy.sim@arm").unwrap();
        assert_eq!(request.name.instance.as_deref(), Some("arm"));
        assert!(request.args.is_empty());
        for text in ["lucy.sim@:cube", "lucy.sim@arm:", "lucy.sim:cube"] {
            assert!(StartRequest::parse(text).is_err(), "{text}");
        }
    }
}
