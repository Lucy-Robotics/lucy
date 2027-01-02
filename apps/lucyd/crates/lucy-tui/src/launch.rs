mod autostart;
mod feedback;
mod folding;
mod plan;

use std::collections::{BTreeMap, BTreeSet};
use std::time::{Duration, Instant};

use lucyd_proto::{ActiveState, Command, JobKind, UnitSummary};

use crate::app::{App, Key};
use crate::catalog::{
    stage, unit_rank, Link, Section, ADD_INTERFACE, ADD_ROBOT, DEFAULT_ROBOT, HARDWARE_UNIT,
    PANEL_SESSION, PANEL_UNIT, PANEL_URL, SIMULATION_UNIT, WINDOW_UNIT,
};
use crate::last_robot::LastRobot;

const STILL_STOPPING: &str = "Still stopping…";
const LINK_FEEDBACK: Duration = Duration::from_secs(3);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Row<'a> {
    Section(Section),
    Unit(&'a UnitSummary),
    Robot(&'a str),
    /// Under Gazebo: whether it runs without its window.
    Headless,
    Link(Link),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status {
    Running,
    Loading,
    Stopping,
    Calibration,
    Failed,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Message {
    pub text: String,
    pub warning: bool,
    pub until: Instant,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Page {
    Link(Link),
    Panel,
}

#[derive(Debug, Default)]
pub struct Held {
    after: BTreeSet<String>,
    failed: BTreeSet<String>,
    starts: Vec<Command>,
    listing: bool,
}

impl Held {
    fn is_free(&self) -> bool {
        self.after.is_empty() && self.failed.is_empty()
    }
}

#[derive(Debug, Default)]
pub struct Launch {
    pub cursor: usize,
    pub folded: BTreeSet<Section>,
    pub confirm_exit: bool,
    pub message: Option<Message>,
    pub open: Option<Page>,
    pub open_panel_at_launch: bool,
    pub panel_url: Option<String>,
    pub panel_network_urls: Vec<String>,
    feedback: Option<(Page, bool, Instant)>,
    height: Option<u16>,
    pub last: Option<LastRobot>,
    pub last_changed: bool,
    pub headless: bool,
    autostarted: bool,
    /// Units, or keys of starts lucyd has not answered yet, that should end up on or off.
    expects: BTreeMap<String, bool>,
    /// Keys of the starts whose unit is not known yet.
    asked: BTreeSet<String>,
    held: Option<Held>,
    /// Tools to start on the instance of the robot being started, once lucyd names it.
    tools: Vec<Tool>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Tool {
    template: String,
    args: Vec<String>,
    key: String,
}

impl Launch {
    pub fn forget_requests(&mut self) -> bool {
        let pending = !self.expects.is_empty() || self.held.is_some();
        self.expects.clear();
        self.asked.clear();
        self.held = None;
        self.tools.clear();
        pending
    }
}

fn instance(unit: &str) -> Option<&str> {
    unit.split_once('@').map(|(_, instance)| instance)
}

/// What stands for a start until lucyd tells its unit: `<template>@<arg>:<arg>`.
pub fn request_key(command: &Command) -> Option<String> {
    match command {
        Command::Start { unit, args } if unit.ends_with('@') => {
            Some(format!("{unit}{}", args.join(":")))
        }
        Command::Start { unit, .. } => Some(unit.clone()),
        _ => None,
    }
}

/// The arguments that start `unit` for `robot`: the others keep their default.
pub fn robot_arguments(unit: &UnitSummary, robot: &str) -> Vec<String> {
    let count = unit
        .args
        .iter()
        .rposition(|arg| arg.module_type.is_some())
        .map_or(0, |last| last + 1);
    unit.args[..count]
        .iter()
        .map(|arg| match arg.module_type {
            Some(_) => robot.to_string(),
            None => arg.default.clone().unwrap_or_default(),
        })
        .collect()
}

fn present(unit: &UnitSummary) -> bool {
    unit.job.is_some() || unit.state != ActiveState::Inactive
}

fn live(unit: &UnitSummary) -> bool {
    unit.job.is_some() || !matches!(unit.state, ActiveState::Inactive | ActiveState::Failed)
}

fn status_of(unit: &UnitSummary) -> Option<Status> {
    match (unit.job, unit.state) {
        (Some(JobKind::Stop), _) | (_, ActiveState::Deactivating) => Some(Status::Stopping),
        (Some(_), _) | (_, ActiveState::Activating) => Some(Status::Loading),
        (None, ActiveState::Active) => Some(Status::Running),
        (None, ActiveState::Failed) => Some(Status::Failed),
        (None, ActiveState::Inactive) => None,
    }
}

fn takes_robot(unit: &UnitSummary) -> bool {
    unit.template && unit.args.iter().any(|arg| arg.module_type.is_some())
}

fn section_of(unit: &UnitSummary) -> Section {
    if unit.name == PANEL_UNIT {
        Section::Interfaces
    } else if unit.tags.iter().any(|tag| tag == "robot") {
        Section::Backend
    } else {
        Section::Tools
    }
}

impl App {
    fn launch_units(&self, section: Section) -> Vec<&UnitSummary> {
        let mut units: Vec<&UnitSummary> = self
            .units()
            .filter(|unit| unit.instance_of.is_none() && unit.unavailable.is_none())
            .filter(|unit| !unit.tags.is_empty() && section_of(unit) == section)
            .collect();
        units.sort_by_key(|unit| unit_rank(&unit.name));
        units
    }

    pub fn robots(&self) -> Vec<&str> {
        let types: BTreeSet<&str> = self
            .units()
            .filter(|unit| unit.template && !unit.tags.is_empty())
            .flat_map(|unit| &unit.args)
            .filter_map(|arg| arg.module_type.as_deref())
            .collect();
        let mut robots: Vec<&str> = self
            .modules
            .iter()
            .filter(|module| types.contains(module.module_type.as_str()))
            .map(|module| module.id.as_str())
            .collect();
        robots.sort_by_key(|robot| (*robot != DEFAULT_ROBOT, self.robot_label(robot)));
        robots
    }

    pub fn robot_label<'a>(&'a self, robot: &'a str) -> &'a str {
        self.modules
            .iter()
            .find(|module| module.id == robot)
            .and_then(|module| module.name.as_deref())
            .unwrap_or(robot)
    }

    pub fn section_items(&self, section: Section) -> Vec<Row<'_>> {
        let units = || self.launch_units(section).into_iter().map(Row::Unit);
        match section {
            Section::Robot => self
                .robots()
                .into_iter()
                .map(Row::Robot)
                .chain([Row::Link(ADD_ROBOT)])
                .collect(),
            Section::Interfaces => units().chain([Row::Link(ADD_INTERFACE)]).collect(),
            Section::Backend => units()
                .flat_map(|row| {
                    let has_window = matches!(row, Row::Unit(unit) if unit.name == SIMULATION_UNIT)
                        && self.unit(WINDOW_UNIT).is_some();
                    [Some(row), has_window.then_some(Row::Headless)]
                })
                .flatten()
                .collect(),
            Section::Tools => units().collect(),
        }
    }

    fn shown_sections(&self) -> impl Iterator<Item = Section> + '_ {
        Section::ALL.into_iter().filter(|section| {
            *section != Section::Tools || !self.launch_units(Section::Tools).is_empty()
        })
    }

    pub fn launch_rows(&self) -> Vec<Row<'_>> {
        let mut rows = vec![];
        for section in self.shown_sections() {
            rows.push(Row::Section(section));
            if !self.launch.folded.contains(&section) {
                rows.extend(self.section_items(section));
            }
        }
        rows
    }

    fn is_on(&self, name: &str) -> bool {
        match self.launch.expects.get(name) {
            Some(wanted) => *wanted,
            None => self.unit(name).is_some_and(present),
        }
    }

    fn on_units(&self, unit: &UnitSummary) -> Vec<String> {
        if !unit.template {
            return self
                .is_on(&unit.name)
                .then(|| unit.name.clone())
                .into_iter()
                .collect();
        }
        let known = self
            .units()
            .filter(|known| known.instance_of.as_deref() == Some(&unit.name))
            .map(|known| known.name.as_str());
        let asked = self.launch.expects.keys().map(String::as_str);
        known
            .chain(asked.filter(|name| name.starts_with(&unit.name)))
            .collect::<BTreeSet<&str>>()
            .into_iter()
            .filter(|name| self.is_on(name))
            .map(String::from)
            .collect()
    }

    fn robot_of(&self, unit: &str) -> String {
        let Some((template, instance)) = unit.split_once('@') else {
            return String::new();
        };
        let position = self
            .unit(&format!("{template}@"))
            .and_then(|unit| unit.args.iter().position(|arg| arg.module_type.is_some()))
            .unwrap_or_default();
        self.instances
            .iter()
            .find(|known| known.instance == instance)
            .and_then(|known| known.args.get(position).map(String::as_str))
            // A start lucyd has not answered yet is known by its arguments.
            .or_else(|| instance.split(':').nth(position))
            .unwrap_or(instance)
            .into()
    }

    fn stacks(&self) -> Vec<(&UnitSummary, String)> {
        let mut stacks: Vec<(&UnitSummary, String)> = self
            .launch_units(Section::Backend)
            .into_iter()
            .flat_map(|unit| {
                self.on_units(unit)
                    .into_iter()
                    .map(move |name| (unit, name))
            })
            .collect();
        stacks.sort_by_key(|(_, name)| !self.unit(name).is_none_or(live));
        stacks
    }

    fn units_behind(&self, row: &Row) -> Vec<String> {
        match row {
            Row::Unit(unit) => self.on_units(unit),
            Row::Robot(robot) => self
                .stacks()
                .into_iter()
                .map(|(_, name)| name)
                .filter(|name| self.robot_of(name) == *robot)
                .collect(),
            Row::Section(_) | Row::Link(_) | Row::Headless => vec![],
        }
    }

    pub fn is_checked(&self, row: &Row) -> bool {
        match row {
            Row::Headless => self.launch.headless,
            _ => !self.units_behind(row).is_empty(),
        }
    }

    pub fn is_dimmed(&self, row: &Row) -> bool {
        matches!(row, Row::Unit(unit)
            if section_of(unit) == Section::Tools && takes_robot(unit) && self.stacks().is_empty())
    }

    pub fn row_status(&self, row: &Row) -> Option<Status> {
        let on = self.units_behind(row);
        if let Some(name) = on.first() {
            return self.unit_status(name);
        }
        let backends = self.launch_units(Section::Backend);
        self.units()
            .filter(|known| match row {
                Row::Unit(unit) => {
                    known.name == unit.name || known.instance_of.as_deref() == Some(&unit.name)
                }
                Row::Robot(robot) => {
                    self.robot_of(&known.name) == *robot
                        && (backends.iter())
                            .any(|unit| known.instance_of.as_deref() == Some(&unit.name))
                }
                Row::Section(_) | Row::Link(_) | Row::Headless => false,
            })
            .find_map(status_of)
    }

    fn unit_status(&self, name: &str) -> Option<Status> {
        let held = self.launch.held.as_ref().is_some_and(|held| {
            let mut starts = held.starts.iter().filter_map(request_key);
            starts.any(|key| key == name) || self.launch.tools.iter().any(|tool| tool.key == name)
        });
        if held {
            return Some(Status::Stopping);
        }
        let status = self
            .unit(name)
            .and_then(status_of)
            .unwrap_or(Status::Loading);
        let uncalibrated = name.starts_with(HARDWARE_UNIT)
            && instance(name)
                .and_then(|instance| self.unit(&format!("hardware.calibrated@{instance}")))
                .is_some_and(|unit| status_of(unit) == Some(Status::Failed));
        if status == Status::Running && uncalibrated {
            return Some(Status::Calibration);
        }
        Some(status)
    }

    pub fn stage_hint(&self, row: &Row) -> Option<String> {
        let Row::Unit(unit) = row else {
            return None;
        };
        if section_of(unit) != Section::Backend || self.row_status(row) != Some(Status::Loading) {
            return None;
        }
        let name = self.units_behind(row).into_iter().next()?;
        let mut stages: Vec<(usize, &str, bool)> = self
            .units()
            .filter(|known| instance(&known.name) == instance(&name) && present(known))
            .filter_map(|known| {
                let (rank, label) = stage(&known.name)?;
                Some((rank, label, status_of(known) == Some(Status::Loading)))
            })
            .collect();
        stages.sort();
        let waiting = stages.iter().position(|(_, _, loading)| *loading)?;
        Some(format!(
            "{}/{} {}...",
            waiting + 1,
            stages.len(),
            stages[waiting].1
        ))
    }

    pub(crate) fn press_launch(&mut self, key: Key) -> Vec<Command> {
        let rows = self.launch_rows();
        let cursor = self.launch.cursor.min(rows.len() - 1);
        let current = rows[cursor];
        match key {
            Key::Up | Key::Char('k') => {
                self.launch.cursor = (cursor + rows.len() - 1) % rows.len();
            }
            Key::Down | Key::Char('j') => self.launch.cursor = (cursor + 1) % rows.len(),
            Key::Left | Key::Right | Key::Enter | Key::Char(' ') => match current {
                Row::Section(section) => {
                    let fold = match key {
                        Key::Left => true,
                        Key::Right => false,
                        _ => !self.launch.folded.contains(&section),
                    };
                    self.fold_section(section, fold);
                }
                _ if matches!(key, Key::Left | Key::Right) => {}
                Row::Link(link) => self.launch.open = Some(Page::Link(link)),
                Row::Headless => return self.toggle_headless(),
                Row::Unit(_) | Row::Robot(_) => return self.toggle(),
            },
            Key::Char('o' | 'O') if self.panel_runs() => self.launch.open = Some(Page::Panel),
            Key::Char('o' | 'O') => self.warn("Control Panel is not running", 3),
            _ => {}
        }
        vec![]
    }

    /// Remembered for the next simulations, and applied to the ones that run.
    fn toggle_headless(&mut self) -> Vec<Command> {
        self.launch.headless = !self.launch.headless;
        let of_template = |template: &str| -> Vec<&str> {
            self.units()
                .filter(|unit| unit.instance_of.as_deref() == Some(template) && live(unit))
                .filter_map(|unit| instance(&unit.name))
                .collect()
        };
        if self.launch.headless {
            let windows = of_template(WINDOW_UNIT).into_iter();
            return windows
                .map(|instance| Command::Stop {
                    unit: format!("{WINDOW_UNIT}{instance}"),
                })
                .collect();
        }
        let simulations = of_template(SIMULATION_UNIT).into_iter();
        simulations
            .map(|instance| Command::Start {
                unit: format!("{WINDOW_UNIT}{instance}"),
                args: vec![],
            })
            .collect()
    }

    fn toggle(&mut self) -> Vec<Command> {
        let rows = self.launch_rows();
        let row = rows[self.launch.cursor.min(rows.len() - 1)];
        let planned = if self.is_checked(&row) {
            Ok(self.plan_off(&row))
        } else {
            self.plan_on(&row)
        };
        match planned {
            Ok(plan) => self.apply(plan),
            Err(error) => {
                self.warn(error, 3);
                vec![]
            }
        }
    }
}
