mod detail;
mod glyph;
mod picker;
mod status;
mod tree;

use ratatui::layout::{Constraint, Layout};
use ratatui::Frame;

use crate::app::{App, Panel};

pub fn draw(frame: &mut Frame, app: &App) {
    let [main, bar] =
        Layout::vertical([Constraint::Min(1), Constraint::Length(1)]).areas(frame.area());
    let [left, right] =
        Layout::horizontal([Constraint::Percentage(40), Constraint::Percentage(60)]).areas(main);
    tree::draw(frame, left, app);
    match app.panel {
        Panel::Detail => detail::draw_detail(frame, right, app),
        Panel::Dependencies => detail::draw_dependencies(frame, right, app),
    }
    status::draw(frame, bar, app);
    if let Some(picker) = &app.picker {
        picker::draw(frame, main, picker);
    }
}
