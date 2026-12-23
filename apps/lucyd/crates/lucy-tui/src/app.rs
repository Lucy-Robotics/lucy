use std::collections::BTreeSet;
use std::net::SocketAddr;

use lucyd_proto::{ActiveState, Command, DepNode, JobKind, ModuleInfo, UnitDetail, UnitSummary};

use crate::rows::{rows, Row};

const ROBOT_MODULE_TYPE: &str = "robot";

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
pub enum Panel {
    Detail,
    Dependencies,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Picker {
    pub template: String,
    pub choices: Vec<String>,
    pub cursor: usize,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Key {
    Up,
    Down,
    Left,
    Right,
    Enter,
    Escape,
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

pub struct App {
    pub link: Link,
    pub modules: Vec<ModuleInfo>,
    pub expanded: BTreeSet<String>,
    pub cursor: usize,
    pub panel: Panel,
    pub detail: Option<UnitDetail>,
    pub tree: Option<DepNode>,
    pub picker: Option<Picker>,
    pub notice: Option<String>,
    pub running: bool,
    seeded: bool,
}

impl Default for App {
    fn default() -> App {
        App {
            link: Link::Connecting { address: None },
            modules: Vec::new(),
            expanded: BTreeSet::new(),
            cursor: 0,
            panel: Panel::Detail,
            detail: None,
            tree: None,
            picker: None,
            notice: None,
            running: true,
            seeded: false,
        }
    }
}

impl App {
    pub fn rows(&self) -> Vec<Row<'_>> {
        rows(&self.modules, &self.expanded)
    }

    pub fn selected_unit(&self) -> Option<UnitSummary> {
        self.rows().get(self.cursor).and_then(Row::unit).cloned()
    }

    pub fn update(&mut self, input: Input) -> Vec<Command> {
        match input {
            Input::Key(key) if self.picker.is_some() => self.pick(key),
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
                vec![Command::Subscribe, Command::List]
            }
            Input::Disconnected => {
                if let Link::Connected { address, .. } = self.link {
                    self.link = Link::Connecting {
                        address: Some(address),
                    };
                }
                vec![]
            }
            Input::Modules(modules) => self.load(modules),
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
            Input::State { unit, state, job } => self.track(&unit, state, job),
            Input::Reloaded => vec![Command::List],
            Input::Failed(error) => {
                self.notice = Some(error);
                vec![]
            }
        }
    }

    fn press(&mut self, key: Key) -> Vec<Command> {
        self.notice = None;
        let selected = self.selected_unit();
        match key {
            Key::Char('q') => {
                self.running = false;
                vec![]
            }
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
            Key::Char('R') => vec![Command::Reload],
            Key::Char('s') => match selected {
                Some(unit) if unit.template => self.open_picker(unit.name),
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

    fn pick(&mut self, key: Key) -> Vec<Command> {
        let Some(picker) = self.picker.as_mut() else {
            return vec![];
        };
        match key {
            Key::Up | Key::Char('k') => picker.cursor = picker.cursor.saturating_sub(1),
            Key::Down | Key::Char('j') => {
                picker.cursor = (picker.cursor + 1).min(picker.choices.len() - 1)
            }
            Key::Escape | Key::Char('q') => self.picker = None,
            Key::Enter | Key::Char('s') => {
                let unit = format!("{}{}", picker.template, picker.choices[picker.cursor]);
                self.picker = None;
                return vec![Command::Start { unit, arg: None }];
            }
            _ => {}
        }
        vec![]
    }

    fn open_picker(&mut self, template: String) -> Vec<Command> {
        let choices: Vec<String> = self
            .modules
            .iter()
            .filter(|module| module.module_type == ROBOT_MODULE_TYPE)
            .map(|module| module.id.clone())
            .collect();
        if choices.is_empty() {
            self.notice = Some("no robot module is installed to instantiate this template".into());
        } else {
            self.picker = Some(Picker {
                template,
                choices,
                cursor: 0,
            });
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
        let notice = match self.rows().get(self.cursor) {
            Some(Row::Module { module, .. }) if module.units.is_empty() => {
                Some(format!("module {} declares no unit", module.id))
            }
            Some(Row::Module { module, .. }) => {
                Some(format!("pick a unit of module {}", module.id))
            }
            _ => None,
        };
        self.notice = notice;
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
        let rows = self.rows();
        let module = match rows.get(self.cursor) {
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
                .filter(|module| !module.units.is_empty())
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
        self.refresh()
    }

    fn track(&mut self, name: &str, state: ActiveState, job: Option<JobKind>) -> Vec<Command> {
        let known = self
            .modules
            .iter_mut()
            .flat_map(|module| module.units.iter_mut())
            .find(|unit| unit.name == name);
        let Some(unit) = known else {
            return vec![Command::List];
        };
        unit.state = state;
        unit.job = job;
        if self.selected_unit().is_some_and(|unit| unit.name == name) {
            return self.refresh();
        }
        match (&self.tree, self.panel) {
            (Some(tree), Panel::Dependencies) if contains(tree, name) => self.refresh(),
            _ => vec![],
        }
    }
}

fn contains(node: &DepNode, name: &str) -> bool {
    node.name == name || node.children.iter().any(|child| contains(child, name))
}

#[cfg(test)]
#[path = "app_tests.rs"]
mod tests;
