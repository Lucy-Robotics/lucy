use std::collections::BTreeSet;
use std::net::SocketAddr;

use lucyd_proto::{
    ActiveState, Command, DepNode, InstanceInfo, JobKind, ModuleInfo, UnitDetail, UnitKind,
    UnitSummary,
};

use crate::launch::{robot_arguments, Launch, Page};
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
    Detach,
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
    /// lucyd queued the start known as `asked` (see `request_key`), for this unit.
    Started {
        asked: String,
        unit: String,
    },
    Reloaded,
    Failed(String),
    Opened {
        page: Page,
        opened: bool,
    },
    Tick,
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
    pub launch: Launch,
    pub expanded: BTreeSet<String>,
    pub seeded: bool,
    pub cursor: usize,
    pub panel: Panel,
    pub detail: Option<UnitDetail>,
    pub tree: Option<DepNode>,
    pub notice: Option<String>,
    pub picker: Option<Picker>,
    pub quitting: bool,
    pub running: bool,
}

impl Default for App {
    fn default() -> App {
        App {
            link: Link::Connecting { address: None },
            tab: Tab::Launch,
            modules: Vec::new(),
            instances: Vec::new(),
            launch: Launch::default(),
            expanded: BTreeSet::new(),
            seeded: false,
            cursor: 0,
            panel: Panel::Detail,
            detail: None,
            tree: None,
            notice: None,
            picker: None,
            quitting: false,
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
                self.launch.forget_requests();
                self.running &= !self.quitting;
                if let Link::Connected { address, .. } = self.link {
                    self.link = Link::Connecting {
                        address: Some(address),
                    };
                }
                vec![]
            }
            Input::Modules(modules) => {
                let mut commands = self.load(modules);
                commands.extend(self.settle(true));
                self.remember_robot();
                commands.extend(self.autostart());
                self.open_panel_at_launch();
                commands
            }
            Input::Instances(instances) => {
                self.instances = instances;
                self.remember_robot();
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
                let mut commands = self.track(&unit, state, job);
                commands.extend(self.settle(false));
                self.remember_robot();
                self.open_panel_at_launch();
                commands
            }
            Input::Started { asked, unit } => self.started(&asked, &unit),
            Input::Reloaded => vec![Command::List, Command::Instances],
            Input::Failed(_) if self.quitting => vec![],
            Input::Failed(error) => {
                let text = if self.launch.forget_requests() {
                    format!("Apply failed: {error}")
                } else {
                    error.clone()
                };
                self.warn(text, 10);
                self.notice = Some(error);
                vec![]
            }
            Input::Opened { page, opened } => {
                self.opened(page, opened);
                vec![]
            }
            Input::Tick => {
                self.expire_message();
                vec![]
            }
        }
    }

    fn press(&mut self, key: Key) -> Vec<Command> {
        self.notice = None;
        if key == Key::Detach {
            self.running = false;
            return vec![];
        }
        if self.quitting {
            return vec![];
        }
        if self.launch.confirm_exit {
            return self.press_quit_box(key);
        }
        if self.picker.is_some() {
            return self.press_picker(key);
        }
        match key {
            Key::Char('q' | 'Q') => {
                self.launch.confirm_exit = true;
                vec![]
            }
            Key::Char('D') => {
                self.running = false;
                vec![]
            }
            Key::Char('d') if self.tab == Tab::Launch => {
                self.running = false;
                vec![]
            }
            Key::Char('x' | 'X') if self.tab == Tab::Launch => {
                self.launch.confirm_exit = true;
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

    fn press_quit_box(&mut self, key: Key) -> Vec<Command> {
        match key {
            Key::Char('q' | 'Q' | 'x' | 'X' | 'y' | 'Y') => {
                self.launch.confirm_exit = false;
                if matches!(self.link, Link::Connected { .. }) {
                    self.quitting = true;
                    return vec![Command::Shutdown];
                }
                self.running = false;
            }
            Key::Escape | Key::Char('n' | 'N') => self.launch.confirm_exit = false,
            _ => {}
        }
        vec![]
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
                    args: vec![],
                }],
                None => self.explain_no_unit(),
            },
            Key::Char('x') => self.on_runnable(selected, |unit| Command::Stop { unit }),
            Key::Char('r') => self.on_runnable(selected, |unit| Command::Restart { unit }),
            _ => vec![],
        }
    }

    fn start_template(&mut self, unit: UnitSummary) -> Vec<Command> {
        let kind = unit.args.iter().find_map(|arg| arg.module_type.as_deref());
        let Some(kind) = kind else {
            return vec![Command::Start {
                unit: unit.name,
                args: vec![],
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
                let args = self
                    .unit(&picker.template)
                    .map(|unit| robot_arguments(unit, &robot))
                    .unwrap_or_default();
                return vec![Command::Start {
                    unit: picker.template,
                    args,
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
        self.launch.cursor = self
            .launch
            .cursor
            .min(self.launch_rows().len().saturating_sub(1));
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
