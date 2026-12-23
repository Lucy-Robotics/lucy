use lucyd_proto::{ActiveState, UnitKind, UnitSummary};
use ratatui::style::{Color, Style};
use ratatui::text::Span;

pub fn state(state: ActiveState) -> Span<'static> {
    let (glyph, color) = match state {
        ActiveState::Active => ("●", Color::Green),
        ActiveState::Activating | ActiveState::Deactivating => ("◐", Color::Yellow),
        ActiveState::Failed => ("✗", Color::Red),
        ActiveState::Inactive => ("○", Color::DarkGray),
    };
    Span::styled(glyph, Style::new().fg(color))
}

pub fn unit(unit: &UnitSummary) -> Span<'static> {
    if unit.template {
        Span::styled("◇", Style::new().fg(Color::Cyan))
    } else if unit.kind == UnitKind::Oneshot && unit.state == ActiveState::Active {
        // A oneshot that succeeded is done, not running: hollow, unlike a live service.
        Span::styled("○", Style::new().fg(Color::Green))
    } else {
        state(unit.state)
    }
}
