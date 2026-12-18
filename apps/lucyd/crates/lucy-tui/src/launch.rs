use std::collections::{BTreeMap, BTreeSet};

use lucyd_proto::{ActiveState, Command, UnitSummary};

use crate::app::{App, Key};

pub const PANEL_UNIT: &str = "control_panel.dev";
pub const PANEL_URL: &str = "http://localhost:4004";

#[derive(Clone, Debug)]
pub struct Section<'a> {
    pub tag: &'a str,
    pub units: Vec<&'a UnitSummary>,
    pub takes_robot: bool,
}

pub fn short_name(unit: &UnitSummary) -> &str {
    let name = unit
        .name
        .strip_prefix(&format!("{}.", unit.module))
        .unwrap_or(&unit.name);
    name.split('@').next().unwrap_or(name)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Focus {
    Robots,
    Sections,
}

impl App {
    pub fn sections(&self) -> Vec<Section<'_>> {
        let mut by_tag: BTreeMap<&str, Vec<&UnitSummary>> = BTreeMap::new();
        for unit in self.units() {
            if unit.instance_of.is_some() || unit.unavailable.is_some() {
                continue;
            }
            for tag in &unit.tags {
                by_tag.entry(tag.as_str()).or_default().push(unit);
            }
        }
        let mut sections: Vec<Section> = by_tag
            .into_iter()
            .map(|(tag, units)| Section {
                tag,
                takes_robot: units
                    .iter()
                    .any(|unit| unit.template && unit.arg_module_type.is_some()),
                units,
            })
            .collect();
        sections.sort_by_key(|section| !section.takes_robot);
        sections
    }

    pub fn launch_items(&self) -> Vec<&UnitSummary> {
        self.sections()
            .into_iter()
            .flat_map(|section| section.units)
            .collect()
    }

    pub fn selected_item(&self) -> Option<&UnitSummary> {
        self.launch_items().get(self.item_cursor).copied()
    }

    pub fn no_launch_reason(&self) -> &'static str {
        if self.units().any(|unit| !unit.tags.is_empty()) {
            "every tagged unit needs a module that is not installed"
        } else {
            "no unit is tagged: add `tags = [...]` to a unit in its module.toml"
        }
    }

    pub fn arg_types(&self) -> BTreeSet<&str> {
        self.units()
            .filter(|unit| unit.template && !unit.tags.is_empty())
            .filter_map(|unit| unit.arg_module_type.as_deref())
            .collect()
    }

    pub fn robots(&self) -> Vec<&str> {
        let types = self.arg_types();
        self.modules
            .iter()
            .filter(|module| types.contains(module.module_type.as_str()))
            .map(|module| module.id.as_str())
            .collect()
    }

    pub fn selected_robot(&self) -> Option<&str> {
        self.robots().get(self.robot_cursor).copied()
    }

    pub fn launch_unit(&self, unit: &UnitSummary) -> Option<String> {
        if unit.template {
            self.selected_robot()
                .map(|robot| format!("{}{robot}", unit.name))
        } else {
            Some(unit.name.clone())
        }
    }

    pub fn instance_units(&self, instance: &str) -> Vec<&UnitSummary> {
        let suffix = format!("@{instance}");
        self.units()
            .filter(|unit| {
                unit.instance_of.is_some()
                    && !unit.tags.is_empty()
                    && unit.name.ends_with(&suffix)
                    && unit.state != ActiveState::Inactive
            })
            .collect()
    }

    pub(crate) fn press_launch(&mut self, key: Key) -> Vec<Command> {
        match key {
            Key::Up | Key::Char('k') => self.move_launch(-1),
            Key::Down | Key::Char('j') => self.move_launch(1),
            Key::Left | Key::Char('h') => self.focus = Focus::Robots,
            Key::Right | Key::Char('l') => self.focus = Focus::Sections,
            Key::Enter if self.focus == Focus::Robots => self.focus = Focus::Sections,
            Key::Enter | Key::Char('s') => return self.launch(),
            Key::Char('x') => return self.on_running(|unit| Command::Stop { unit }),
            Key::Char('r') => return self.on_running(|unit| Command::Restart { unit }),
            _ => {}
        }
        vec![]
    }

    fn move_launch(&mut self, step: isize) {
        let len = match self.focus {
            Focus::Robots => self.robots().len(),
            Focus::Sections => self.launch_items().len(),
        };
        let cursor = match self.focus {
            Focus::Robots => &mut self.robot_cursor,
            Focus::Sections => &mut self.item_cursor,
        };
        *cursor = cursor
            .saturating_add_signed(step)
            .min(len.saturating_sub(1));
    }

    fn launch_target(&mut self) -> Option<(UnitSummary, String)> {
        let Some(item) = self
            .launch_items()
            .get(self.item_cursor)
            .map(|&unit| unit.clone())
        else {
            self.notice = Some(self.no_launch_reason().into());
            return None;
        };
        match self.launch_unit(&item) {
            Some(unit) => Some((item, unit)),
            None => {
                let kind = item.arg_module_type.as_deref().unwrap_or("argument");
                self.notice = Some(format!("no {kind} module is installed"));
                None
            }
        }
    }

    fn launch(&mut self) -> Vec<Command> {
        let Some((item, unit)) = self.launch_target() else {
            return vec![];
        };
        let arg = if item.template && item.arg_module_type.is_some() {
            self.selected_robot().map(String::from)
        } else {
            None
        };
        vec![Command::Start { unit, arg }]
    }

    fn on_running(&mut self, command: impl Fn(String) -> Command) -> Vec<Command> {
        let Some((_, unit)) = self.launch_target() else {
            return vec![];
        };
        if self
            .unit(&unit)
            .is_some_and(|known| known.state != ActiveState::Inactive)
        {
            vec![command(unit)]
        } else {
            self.notice = Some(format!("{unit} is not running"));
            vec![]
        }
    }
}
