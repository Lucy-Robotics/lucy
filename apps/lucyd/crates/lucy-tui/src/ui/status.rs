use ratatui::layout::Rect;
use ratatui::style::{Color, Style};
use ratatui::text::{Line, Span};
use ratatui::widgets::Paragraph;
use ratatui::Frame;

use crate::app::{App, Link, Tab};

const LAUNCH_HINTS: &str = "tab units  ←→ robot/sections  s start  x stop  r restart  q quit";
const UNITS_HINTS: &str = "tab launch  s start  x stop  r restart  d deps  R reload  q quit";

pub fn draw(frame: &mut Frame, area: Rect, app: &App) {
    frame.render_widget(Paragraph::new(line(app)), area);
}

pub fn line(app: &App) -> Line<'static> {
    let (dot, text) = match &app.link {
        Link::Connected {
            address, version, ..
        } => (Color::Green, format!(" lucyd {version} on {address}")),
        Link::Connecting {
            address: Some(address),
        } => (
            Color::Red,
            format!(" lucyd unreachable on {address}, reconnecting…"),
        ),
        Link::Connecting { address: None } => (Color::Red, " connecting…".to_string()),
    };
    let mut spans = vec![
        Span::styled("●", Style::new().fg(dot)),
        Span::raw(text),
        Span::raw("   "),
    ];
    match &app.notice {
        Some(notice) => spans.push(Span::styled(notice.clone(), Style::new().fg(Color::Red))),
        None => {
            let hints = match app.tab {
                Tab::Launch => LAUNCH_HINTS,
                Tab::Units => UNITS_HINTS,
            };
            spans.push(Span::styled(hints, Style::new().fg(Color::DarkGray)));
        }
    }
    Line::from(spans)
}

#[cfg(test)]
mod tests {
    use ratatui::backend::TestBackend;
    use ratatui::style::Color;
    use ratatui::Terminal;

    use super::*;

    fn rendered(app: &App) -> (String, Color) {
        let mut terminal = Terminal::new(TestBackend::new(90, 1)).unwrap();
        terminal
            .draw(|frame| draw(frame, frame.area(), app))
            .unwrap();
        let buffer = terminal.backend().buffer().clone();
        let text: String = buffer.content().iter().map(|cell| cell.symbol()).collect();
        (text, buffer[(0, 0)].fg)
    }

    #[test]
    fn connected_daemon_shows_a_green_dot_and_its_version() {
        let app = App {
            link: Link::Connected {
                address: "127.0.0.1:7420".parse().unwrap(),
                version: "0.1.0".into(),
                workspace: "/ws".into(),
            },
            ..App::default()
        };
        let (text, dot) = rendered(&app);
        assert!(
            text.starts_with("● lucyd 0.1.0 on 127.0.0.1:7420"),
            "{text}"
        );
        assert_eq!(dot, Color::Green);
    }

    #[test]
    fn unreachable_daemon_shows_a_red_dot() {
        let app = App {
            link: Link::Connecting {
                address: Some("127.0.0.1:7420".parse().unwrap()),
            },
            ..App::default()
        };
        let (text, dot) = rendered(&app);
        assert!(text.contains("reconnecting"), "{text}");
        assert_eq!(dot, Color::Red);
    }
}
