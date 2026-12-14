use lucyd_proto::{ActiveState, UnitSummary};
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
    } else {
        state(unit.state)
    }
}
