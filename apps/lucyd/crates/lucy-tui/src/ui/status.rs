use ratatui::layout::Rect;
use ratatui::style::{Color, Style};
use ratatui::text::{Line, Span};
use ratatui::Frame;

use crate::app::{App, Link};

pub fn draw(frame: &mut Frame, area: Rect, app: &App) {
    let (dot, texts) = match &app.link {
        Link::Connected {
            address, version, ..
        } => (
            Color::Green,
            vec![format!("lucyd {version} on {address}"), "lucyd".into()],
        ),
        Link::Connecting {
            address: Some(address),
        } => (
            Color::Red,
            vec![
                format!("lucyd unreachable on {address}, reconnecting…"),
                "reconnecting…".into(),
            ],
        ),
        Link::Connecting { address: None } => (Color::Red, vec!["connecting…".into()]),
    };
    let line = texts
        .into_iter()
        .map(|text| Line::from(vec![Span::styled("● ", Style::new().fg(dot)), text.into()]))
        .find(|line| line.width() < area.width as usize);
    if let Some(line) = line {
        frame.render_widget(line.right_aligned(), area);
    }
}

#[cfg(test)]
mod tests {
    use ratatui::backend::TestBackend;
    use ratatui::Terminal;

    use super::*;

    fn rendered(app: &App, width: u16) -> (String, Option<Color>) {
        let mut terminal = Terminal::new(TestBackend::new(width, 1)).unwrap();
        terminal
            .draw(|frame| draw(frame, frame.area(), app))
            .unwrap();
        let cells = terminal.backend().buffer().content().to_vec();
        let dot = cells.iter().find(|cell| cell.symbol() == "●");
        let text = cells.iter().map(|cell| cell.symbol()).collect();
        (text, dot.map(|cell| cell.fg))
    }

    #[test]
    fn connected_daemon_shows_a_green_dot_and_its_version_on_the_right() {
        let app = App {
            link: Link::Connected {
                address: "127.0.0.1:7420".parse().unwrap(),
                version: "0.1.0".into(),
                workspace: "/ws".into(),
            },
            ..App::default()
        };
        let (text, dot) = rendered(&app, 60);
        assert!(text.ends_with(" ● lucyd 0.1.0 on 127.0.0.1:7420"), "{text}");
        assert_eq!(dot, Some(Color::Green));
        assert!(rendered(&app, 20).0.ends_with(" ● lucyd"));
    }

    #[test]
    fn unreachable_daemon_shows_a_red_dot() {
        let app = App {
            link: Link::Connecting {
                address: Some("127.0.0.1:7420".parse().unwrap()),
            },
            ..App::default()
        };
        let (text, dot) = rendered(&app, 90);
        assert!(text.contains("reconnecting"), "{text}");
        assert_eq!(dot, Some(Color::Red));
    }
}
