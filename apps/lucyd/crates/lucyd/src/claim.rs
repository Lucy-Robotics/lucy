use std::fmt;

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub enum Claim {
    Tag(String),
    Slot(String),
}

impl fmt::Display for Claim {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Claim::Tag(tag) => write!(f, "tag `{tag}`"),
            Claim::Slot(slot) => write!(f, "slot `{slot}`"),
        }
    }
}
