use super::*;

impl App {
    pub(super) fn rows_needed(&self, folded: &BTreeSet<Section>) -> usize {
        let items: usize = self
            .shown_sections()
            .filter(|section| !folded.contains(section))
            .map(|section| self.section_items(section).len())
            .sum();
        2 * self.shown_sections().count() + items + 1
    }

    pub fn min_height(&self) -> usize {
        self.rows_needed(&Section::ALL.into())
    }

    pub fn fit(&mut self, height: u16) {
        self.launch.height = Some(height);
        for section in Section::ALL.into_iter().rev() {
            if self.rows_needed(&self.launch.folded) <= height as usize {
                break;
            }
            self.launch.folded.insert(section);
        }
        self.launch.cursor = self
            .launch
            .cursor
            .min(self.launch_rows().len().saturating_sub(1));
    }

    pub(super) fn fold_section(&mut self, section: Section, fold: bool) {
        if fold {
            self.launch.folded.insert(section);
            return;
        }
        let mut opened = self.launch.folded.clone();
        opened.remove(&section);
        let height = self.launch.height.map_or(usize::MAX, usize::from);
        if self.rows_needed(&opened) > height {
            self.warn(format!("Terminal too small to open {}", section.title()), 3);
        } else {
            self.launch.folded = opened;
        }
    }
}
