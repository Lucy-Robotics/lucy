use std::fmt;

use crate::types::{ActiveState, DaemonPhase, JobKind, Relation, UnitKind};

macro_rules! labelled {
    ($kind:ty { $($variant:ident => $label:literal),+ $(,)? }) => {
        impl $kind {
            pub fn label(self) -> &'static str {
                match self {
                    $(<$kind>::$variant => $label),+
                }
            }
        }

        impl fmt::Display for $kind {
            fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
                formatter.write_str(self.label())
            }
        }
    };
}

labelled!(ActiveState {
    Inactive => "inactive",
    Activating => "activating",
    Active => "active",
    Deactivating => "deactivating",
    Failed => "failed",
});

labelled!(UnitKind {
    Service => "service",
    Oneshot => "oneshot",
    Target => "target",
    Timer => "timer",
});

labelled!(JobKind {
    Start => "start",
    Stop => "stop",
    Restart => "restart",
});

labelled!(Relation {
    Requires => "requires",
    Wants => "wants",
});

labelled!(DaemonPhase {
    Loading => "loading",
    Running => "running",
    ShuttingDown => "shutting down",
});

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn labels_match_the_wire_names() {
        for state in [
            ActiveState::Inactive,
            ActiveState::Activating,
            ActiveState::Failed,
        ] {
            assert_eq!(serde_json::to_value(state).unwrap(), state.label());
        }
        assert_eq!(
            serde_json::to_value(UnitKind::Oneshot).unwrap(),
            UnitKind::Oneshot.label()
        );
    }
}
