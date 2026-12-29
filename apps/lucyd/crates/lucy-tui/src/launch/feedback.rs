use super::*;

impl App {
    pub fn link_feedback(&self, link: Link) -> Option<bool> {
        self.launch
            .feedback
            .filter(|(known, _, at)| *known == Page::Link(link) && at.elapsed() < LINK_FEEDBACK)
            .map(|(_, opened, _)| opened)
    }

    pub fn page_url(&self, page: Page) -> &str {
        match page {
            Page::Link(link) => link.url,
            Page::Panel => self.launch.panel_url.as_deref().unwrap_or(PANEL_URL),
        }
    }

    pub(crate) fn open_panel_at_launch(&mut self) {
        if self.launch.open_panel_at_launch && self.panel_runs() {
            self.launch.open_panel_at_launch = false;
            self.launch.open = Some(Page::Panel);
        }
    }

    pub(super) fn panel_runs(&self) -> bool {
        self.unit(PANEL_UNIT)
            .is_some_and(|unit| status_of(unit) == Some(Status::Running))
    }

    pub(crate) fn opened(&mut self, page: Page, opened: bool) {
        self.launch.feedback = Some((page, opened, Instant::now()));
        let url = self.page_url(page);
        let text = if opened {
            format!("Opened {url}")
        } else {
            format!("Open in a browser: {url}")
        };
        self.say(text, 5);
    }

    pub(super) fn say(&mut self, text: impl Into<String>, seconds: u64) {
        self.launch.message = Some(Message {
            text: text.into(),
            warning: false,
            until: Instant::now() + Duration::from_secs(seconds),
        });
    }

    pub(crate) fn warn(&mut self, text: impl Into<String>, seconds: u64) {
        self.say(text, seconds);
        if let Some(message) = self.launch.message.as_mut() {
            message.warning = true;
        }
    }

    pub fn has_timed_text(&self) -> bool {
        self.launch.message.is_some() || self.launch.feedback.is_some()
    }

    pub(crate) fn expire_message(&mut self) {
        if (self.launch.message.as_ref()).is_some_and(|message| Instant::now() >= message.until) {
            self.launch.message = None;
        }
        if (self.launch.feedback).is_some_and(|(_, _, at)| at.elapsed() >= LINK_FEEDBACK) {
            self.launch.feedback = None;
        }
    }
}
