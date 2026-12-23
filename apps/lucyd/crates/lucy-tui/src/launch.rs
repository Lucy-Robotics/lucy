use std::collections::{BTreeMap, BTreeSet};

use lucyd_proto::{ActiveState, Command, UnitSummary};

use crate::app::{App, Key};

pub const PANEL_UNIT: &str = "control_panel.dev";
pub const PANEL_URL: &str = "http://localhost:4004";

/// Starts held back until the stops sent before them are done: lucyd counts a
/// unit that is still stopping as live, and would refuse the exclusive tag.
#[derive(Debug, Default)]
pub struct Waiting {
    pub stopping: BTreeSet<String>,
    pub starts: Vec<Command>,
}

pub enum Target<'a> {
    Robot(&'a str),
    Unit(&'a UnitSummary),
}

pub struct Entry<'a> {
    pub section: String,
    pub target: Target<'a>,
    pub radio: bool,
}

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

    pub fn launch_entries(&self) -> Vec<Entry<'_>> {
        let mut entries: Vec<Entry> = self
            .robots()
            .into_iter()
            .map(|robot| Entry {
                section: self.robot_title(),
                target: Target::Robot(robot),
                radio: true,
            })
            .collect();
        for section in self.sections() {
            for unit in section.units {
                entries.push(Entry {
                    section: section.tag.to_string(),
                    target: Target::Unit(unit),
                    radio: section.takes_robot,
                });
            }
        }
        entries
    }

    fn robot_title(&self) -> String {
        let types: Vec<&str> = self.arg_types().into_iter().collect();
        if types.is_empty() {
            "Pick an argument".into()
        } else {
            format!("Pick a {}", types.join(" / "))
        }
    }

    pub fn is_on(&self, unit: &UnitSummary) -> bool {
        self.launch_unit(unit)
            .and_then(|name| self.unit(&name))
            .is_some_and(|known| known.state != ActiveState::Inactive)
    }

    pub fn is_checked(&self, unit: &UnitSummary) -> bool {
        self.pending
            .get(&unit.name)
            .copied()
            .unwrap_or_else(|| self.is_on(unit))
    }

    pub fn has_unapplied(&self) -> bool {
        self.launch_items()
            .into_iter()
            .any(|unit| self.is_checked(unit) != self.is_on(unit))
    }

    pub(crate) fn press_launch(&mut self, key: Key) -> Vec<Command> {
        match key {
            Key::Up | Key::Char('k') => self.move_launch(-1),
            Key::Down | Key::Char('j') => self.move_launch(1),
            Key::Char(' ') => self.toggle(),
            Key::Enter => return self.apply(),
            _ => {}
        }
        vec![]
    }

    fn move_launch(&mut self, step: isize) {
        let len = self.launch_entries().len();
        self.launch_cursor = self
            .launch_cursor
            .saturating_add_signed(step)
            .min(len.saturating_sub(1));
    }

    fn toggle(&mut self) {
        let entries = self.launch_entries();
        let Some(entry) = entries.get(self.launch_cursor) else {
            self.notice = Some(self.no_launch_reason().into());
            return;
        };
        match entry.target {
            Target::Robot(robot) => {
                let position = self.robots().iter().position(|known| *known == robot);
                self.robot_cursor = position.unwrap_or(self.robot_cursor);
            }
            Target::Unit(unit) => {
                let mut changes = vec![(unit.name.clone(), !self.is_checked(unit))];
                if entry.radio && changes[0].1 {
                    changes.extend(
                        entries
                            .iter()
                            .filter(|other| other.section == entry.section)
                            .filter_map(|other| match other.target {
                                Target::Unit(peer) if peer.name != unit.name => {
                                    Some((peer.name.clone(), false))
                                }
                                _ => None,
                            }),
                    );
                }
                self.pending.extend(changes);
            }
        }
    }

    fn apply(&mut self) -> Vec<Command> {
        let pending = std::mem::take(&mut self.pending);
        let mut stops = vec![];
        let mut starts = vec![];
        let mut notice = None;
        for item in self.launch_items() {
            let Some(&wanted) = pending.get(&item.name) else {
                continue;
            };
            let on = self.is_on(item);
            if wanted == on {
                continue;
            }
            let Some(unit) = self.launch_unit(item) else {
                let kind = item.arg_module_type.as_deref().unwrap_or("argument");
                notice = Some(format!("no {kind} module is installed"));
                continue;
            };
            if wanted {
                let arg = if item.template && item.arg_module_type.is_some() {
                    self.selected_robot().map(String::from)
                } else {
                    None
                };
                starts.push(Command::Start { unit, arg });
            } else {
                stops.push(Command::Stop { unit });
            }
        }
        if notice.is_some() {
            self.notice = notice;
        }
        if stops.is_empty() || starts.is_empty() {
            stops.extend(starts);
            return stops;
        }
        self.waiting = Some(Waiting {
            stopping: stops
                .iter()
                .filter_map(|command| match command {
                    Command::Stop { unit } => Some(unit.clone()),
                    _ => None,
                })
                .collect(),
            starts,
        });
        stops
    }

    pub(crate) fn release(&mut self, unit: &str, state: ActiveState) -> Vec<Command> {
        if !matches!(state, ActiveState::Inactive | ActiveState::Failed) {
            return vec![];
        }
        let Some(waiting) = self.waiting.as_mut() else {
            return vec![];
        };
        waiting.stopping.remove(unit);
        if !waiting.stopping.is_empty() {
            return vec![];
        }
        self.waiting.take().map(|w| w.starts).unwrap_or_default()
    }
}
