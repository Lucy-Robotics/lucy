use std::collections::{BTreeMap, BTreeSet};
use std::net::SocketAddr;

use lucyd_proto::{
    ActiveState, Command, DepNode, InstanceInfo, JobKind, ModuleInfo, UnitDetail, UnitKind,
    UnitSummary,
};

use crate::launch::Waiting;
use crate::rows::{rows, shown, Row};

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Link {
    Connecting {
        address: Option<SocketAddr>,
    },
    Connected {
        address: SocketAddr,
        version: String,
        workspace: String,
    },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Tab {
    Launch,
    Units,
}

impl Tab {
    pub const ALL: [Tab; 2] = [Tab::Launch, Tab::Units];

    pub fn title(self) -> &'static str {
        match self {
            Tab::Launch => "Launch",
            Tab::Units => "Units",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Panel {
    Detail,
    Dependencies,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Key {
    Up,
    Down,
    Left,
    Right,
    Enter,
    Escape,
    Tab,
    BackTab,
    Char(char),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Input {
    Key(Key),
    Connecting {
        address: SocketAddr,
    },
    Connected {
        address: SocketAddr,
        version: String,
        workspace: String,
    },
    Disconnected,
    Modules(Vec<ModuleInfo>),
    Instances(Vec<InstanceInfo>),
    Detail(Box<UnitDetail>),
    Tree(DepNode),
    State {
        unit: String,
        state: ActiveState,
        job: Option<JobKind>,
    },
    Reloaded,
    Failed(String),
}

/// Robot choice opened by starting a template from the Units tab.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Picker {
    pub template: String,
    pub robots: Vec<String>,
    pub cursor: usize,
}

pub struct App {
    pub link: Link,
    pub tab: Tab,
    pub modules: Vec<ModuleInfo>,
    pub instances: Vec<InstanceInfo>,
    pub robot_cursor: usize,
    pub launch_cursor: usize,
    pub pending: BTreeMap<String, bool>,
    pub waiting: Option<Waiting>,
    pub expanded: BTreeSet<String>,
    pub seeded: bool,
    pub cursor: usize,
    pub panel: Panel,
    pub detail: Option<UnitDetail>,
    pub tree: Option<DepNode>,
    pub notice: Option<String>,
    pub picker: Option<Picker>,
    pub running: bool,
}

impl Default for App {
    fn default() -> App {
        App {
            link: Link::Connecting { address: None },
            tab: Tab::Launch,
            modules: Vec::new(),
            instances: Vec::new(),
            robot_cursor: 0,
            launch_cursor: 0,
            pending: BTreeMap::new(),
            waiting: None,
            expanded: BTreeSet::new(),
            seeded: false,
            cursor: 0,
            panel: Panel::Detail,
            detail: None,
            tree: None,
            notice: None,
            picker: None,
            running: true,
        }
    }
}

impl App {
    pub(crate) fn units(&self) -> impl Iterator<Item = &UnitSummary> {
        self.modules.iter().flat_map(|module| &module.units)
    }

    pub fn unit(&self, name: &str) -> Option<&UnitSummary> {
        self.units().find(|unit| unit.name == name)
    }

    pub fn rows(&self) -> Vec<Row<'_>> {
        rows(&self.modules, &self.expanded)
    }

    pub fn selected_unit(&self) -> Option<UnitSummary> {
        self.rows().get(self.cursor).and_then(Row::unit).cloned()
    }

    pub fn update(&mut self, input: Input) -> Vec<Command> {
        match input {
            Input::Key(key) => self.press(key),
            Input::Connecting { address } => {
                self.link = Link::Connecting {
                    address: Some(address),
                };
                vec![]
            }
            Input::Connected {
                address,
                version,
                workspace,
            } => {
                self.link = Link::Connected {
                    address,
                    version,
                    workspace,
                };
                self.notice = None;
                vec![Command::Subscribe, Command::List, Command::Instances]
            }
            Input::Disconnected => {
                self.waiting = None;
                if let Link::Connected { address, .. } = self.link {
                    self.link = Link::Connecting {
                        address: Some(address),
                    };
                }
                vec![]
            }
            Input::Modules(modules) => self.load(modules),
            Input::Instances(instances) => {
                self.instances = instances;
                vec![]
            }
            Input::Detail(detail) => {
                if self
                    .selected_unit()
                    .is_some_and(|unit| unit.name == detail.summary.name)
                {
                    self.detail = Some(*detail);
                }
                vec![]
            }
            Input::Tree(tree) => {
                self.tree = Some(tree);
                vec![]
            }
            Input::State { unit, state, job } => {
                let mut commands = self.release(&unit, state);
                commands.extend(self.track(&unit, state, job));
                commands
            }
            Input::Reloaded => vec![Command::List, Command::Instances],
            Input::Failed(error) => {
                self.waiting = None;
                self.notice = Some(error);
                vec![]
            }
        }
    }

    fn press(&mut self, key: Key) -> Vec<Command> {
        self.notice = None;
        if self.picker.is_some() {
            return self.press_picker(key);
        }
        match key {
            Key::Char('q') => {
                self.running = false;
                vec![]
            }
            Key::Tab | Key::BackTab => {
                self.tab = match self.tab {
                    Tab::Launch => Tab::Units,
                    Tab::Units => Tab::Launch,
                };
                self.refresh()
            }
            Key::Char('R') => vec![Command::Reload],
            key => match self.tab {
                Tab::Launch => self.press_launch(key),
                Tab::Units => self.press_units(key),
            },
        }
    }

    fn press_units(&mut self, key: Key) -> Vec<Command> {
        let selected = self.selected_unit();
        match key {
            Key::Up | Key::Char('k') => self.move_to(self.cursor.saturating_sub(1)),
            Key::Down | Key::Char('j') => self.move_to(self.cursor + 1),
            Key::Enter | Key::Char(' ') => self.fold(None),
            Key::Right | Key::Char('l') => self.fold(Some(true)),
            Key::Left | Key::Char('h') => self.fold(Some(false)),
            Key::Char('d') => {
                self.panel = match self.panel {
                    Panel::Detail => Panel::Dependencies,
                    Panel::Dependencies => Panel::Detail,
                };
                self.refresh()
            }
            Key::Char('s') => match selected {
                Some(unit) if unit.template => self.start_template(unit),
                Some(unit) => vec![Command::Start {
                    unit: unit.name,
                    arg: None,
                }],
                None => self.explain_no_unit(),
            },
            Key::Char('x') => self.on_runnable(selected, |unit| Command::Stop { unit }),
            Key::Char('r') => self.on_runnable(selected, |unit| Command::Restart { unit }),
            _ => vec![],
        }
    }

    fn start_template(&mut self, unit: UnitSummary) -> Vec<Command> {
        let Some(kind) = unit.arg_module_type.as_deref() else {
            return vec![Command::Start {
                unit: unit.name,
                arg: None,
            }];
        };
        let robots: Vec<String> = self
            .modules
            .iter()
            .filter(|module| module.module_type == kind)
            .map(|module| module.id.clone())
            .collect();
        if robots.is_empty() {
            self.notice = Some(format!("no {kind} module is installed"));
        } else {
            self.picker = Some(Picker {
                template: unit.name,
                robots,
                cursor: 0,
            });
        }
        vec![]
    }

    fn press_picker(&mut self, key: Key) -> Vec<Command> {
        let Some(picker) = self.picker.as_mut() else {
            return vec![];
        };
        match key {
            Key::Up | Key::Char('k') => picker.cursor = picker.cursor.saturating_sub(1),
            Key::Down | Key::Char('j') => {
                picker.cursor = (picker.cursor + 1).min(picker.robots.len() - 1)
            }
            Key::Enter | Key::Char(' ') => {
                let picker = self.picker.take().expect("picker is open");
                let robot = picker.robots[picker.cursor].clone();
                return vec![Command::Start {
                    unit: format!("{}{robot}", picker.template),
                    arg: Some(robot),
                }];
            }
            Key::Escape | Key::Char('q') => self.picker = None,
            _ => {}
        }
        vec![]
    }

    fn on_runnable(
        &mut self,
        selected: Option<UnitSummary>,
        command: impl Fn(String) -> Command,
    ) -> Vec<Command> {
        match selected {
            Some(unit) if unit.template => {
                self.notice = Some("pick an instance of this template first".into());
                vec![]
            }
            Some(unit) => vec![command(unit.name)],
            None => self.explain_no_unit(),
        }
    }

    fn explain_no_unit(&mut self) -> Vec<Command> {
        if let Some(Row::Module { module, .. }) = self.rows().get(self.cursor) {
            self.notice = Some(format!("pick a unit of module {}", module.id));
        }
        vec![]
    }

    fn move_to(&mut self, cursor: usize) -> Vec<Command> {
        let last = self.rows().len().saturating_sub(1);
        let cursor = cursor.min(last);
        if cursor == self.cursor {
            return vec![];
        }
        self.cursor = cursor;
        self.detail = None;
        self.tree = None;
        self.refresh()
    }

    fn fold(&mut self, open: Option<bool>) -> Vec<Command> {
        let module = match self.rows().get(self.cursor) {
            Some(Row::Module { module, .. }) => module.id.clone(),
            Some(Row::Unit { unit }) if open == Some(false) => unit.module.clone(),
            _ => return vec![],
        };
        let open = open.unwrap_or(!self.expanded.contains(&module));
        if open {
            self.expanded.insert(module);
        } else {
            self.expanded.remove(&module);
            self.cursor = self
                .rows()
                .iter()
                .position(|row| matches!(row, Row::Module { module: m, .. } if m.id == module))
                .unwrap_or(0);
        }
        vec![]
    }

    fn refresh(&self) -> Vec<Command> {
        if self.tab != Tab::Units {
            return vec![];
        }
        let Some(unit) = self.selected_unit() else {
            return vec![];
        };
        let mut commands = vec![Command::Get {
            unit: unit.name.clone(),
        }];
        if self.panel == Panel::Dependencies {
            commands.push(Command::Tree { unit: unit.name });
        }
        commands
    }

    fn load(&mut self, modules: Vec<ModuleInfo>) -> Vec<Command> {
        let selected = self.selected_unit().map(|unit| unit.name);
        self.modules = modules;
        if !self.seeded {
            self.seeded = true;
            self.expanded = self
                .modules
                .iter()
                .filter(|module| shown(module).next().is_some())
                .map(|module| module.id.clone())
                .collect();
        }
        if let Some(name) = selected {
            if let Some(position) = self
                .rows()
                .iter()
                .position(|row| row.unit().is_some_and(|unit| unit.name == name))
            {
                self.cursor = position;
            }
        }
        self.cursor = self.cursor.min(self.rows().len().saturating_sub(1));
        self.robot_cursor = self.robot_cursor.min(self.robots().len().saturating_sub(1));
        self.launch_cursor = self
            .launch_cursor
            .min(self.launch_entries().len().saturating_sub(1));
        self.refresh()
    }

    fn track(&mut self, name: &str, state: ActiveState, job: Option<JobKind>) -> Vec<Command> {
        let known = self
            .modules
            .iter_mut()
            .flat_map(|module| module.units.iter_mut())
            .find(|unit| unit.name == name);
        let Some(unit) = known else {
            return vec![Command::List, Command::Instances];
        };
        unit.state = state;
        unit.job = job;
        let mut commands = if unit.kind == UnitKind::Target {
            vec![Command::Instances]
        } else {
            vec![]
        };
        let shown = self.selected_unit().is_some_and(|unit| unit.name == name)
            || (self.panel == Panel::Dependencies
                && self.tree.as_ref().is_some_and(|tree| contains(tree, name)));
        if shown {
            commands.extend(self.refresh());
        }
        commands
    }
}

fn contains(node: &DepNode, name: &str) -> bool {
    node.name == name || node.children.iter().any(|child| contains(child, name))
}

#[cfg(test)]
#[path = "app_tests.rs"]
mod tests;
