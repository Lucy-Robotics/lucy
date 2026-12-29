use super::*;

#[derive(Debug, Default)]
pub(super) struct Plan {
    stops: Vec<String>,
    starts: Vec<Command>,
    held: Vec<Command>,
    tools: Vec<Tool>,
    also_on: Vec<String>,
    robot: Option<String>,
}

fn start(unit: String) -> Command {
    Command::Start { unit, args: vec![] }
}

fn tool(unit: &UnitSummary, robot: &str) -> Tool {
    Tool {
        template: unit.name.clone(),
        args: robot_arguments(unit, robot),
        key: format!("{}{robot}", unit.name),
    }
}

impl Tool {
    fn on(&self, instance: &str) -> Command {
        Command::Start {
            unit: format!("{}{instance}", self.template),
            args: self.args.clone(),
        }
    }
}

impl App {
    pub(super) fn plan_off(&self, row: &Row) -> Plan {
        let mut stops = self.units_behind(row);
        let mut starts = vec![];
        match row {
            Row::Unit(unit) if unit.name == PANEL_UNIT => {
                stops.extend(self.is_on(PANEL_SESSION).then(|| PANEL_SESSION.into()));
            }
            Row::Unit(unit) if section_of(unit) == Section::Tools => {}
            _ => {
                let instances: BTreeSet<&str> = stops.iter().filter_map(|n| instance(n)).collect();
                let tools: Vec<String> = self
                    .robot_tools()
                    .into_iter()
                    .map(|(_, name)| name)
                    .filter(|name| instance(name).is_some_and(|i| instances.contains(i)))
                    .collect();
                stops.extend(tools);
                starts.extend(self.keep_panel());
            }
        }
        Plan {
            stops,
            starts,
            ..Plan::default()
        }
    }

    pub(super) fn plan_on(&self, row: &Row) -> Result<Plan, String> {
        match row {
            Row::Robot(robot) => self.plan_stack(None, Some(robot)),
            Row::Unit(unit) if section_of(unit) == Section::Backend => {
                self.plan_stack(Some(unit), None)
            }
            Row::Unit(unit) => {
                if self.row_status(row) == Some(Status::Stopping) {
                    return Err(STILL_STOPPING.into());
                }
                if unit.name == PANEL_UNIT {
                    let session = self.unit(PANEL_SESSION).is_some();
                    let name = if session { PANEL_SESSION } else { PANEL_UNIT };
                    return Ok(Plan {
                        starts: vec![start(name.into())],
                        also_on: vec![PANEL_UNIT.into()],
                        ..Plan::default()
                    });
                }
                if !unit.template {
                    return Ok(Plan {
                        starts: vec![start(unit.name.clone())],
                        ..Plan::default()
                    });
                }
                if let Some((_, stack)) = self.stacks().first() {
                    let tool = tool(unit, &self.robot_of(stack));
                    let mut plan = Plan::default();
                    if self.launch.asked.contains(stack) {
                        plan.tools.push(tool);
                    } else {
                        let instance = instance(stack).unwrap_or_default();
                        plan.starts.push(tool.on(instance));
                    }
                    return Ok(plan);
                }
                let mut plan = self.plan_stack(None, None)?;
                let robot = plan.robot.clone().unwrap_or_default();
                plan.tools.push(tool(unit, &robot));
                Ok(plan)
            }
            Row::Section(_) | Row::Link(_) | Row::Headless => Ok(Plan::default()),
        }
    }

    pub(super) fn plan_stack(
        &self,
        backend: Option<&UnitSummary>,
        robot: Option<&str>,
    ) -> Result<Plan, String> {
        if self.launch.held.is_some() || self.stack_is_stopping() {
            return Err(STILL_STOPPING.into());
        }
        let stacks = self.stacks();
        let robots = self.robots();
        let installed = |robot: &String| robots.contains(&robot.as_str());
        let last = self.launch.last.as_ref();
        let known = robot
            .map(String::from)
            .or_else(|| stacks.first().map(|(_, name)| self.robot_of(name)))
            .or_else(|| last.map(|last| last.robot.clone()).filter(installed));
        let real = backend.is_some_and(|unit| unit.name == HARDWARE_UNIT);
        if real && known.is_none() && robots.len() > 1 {
            return Err("Select a robot first".into());
        }
        let robot = known
            .or_else(|| Some(DEFAULT_ROBOT.to_string()).filter(installed))
            .or_else(|| robots.first().map(|robot| robot.to_string()))
            .ok_or("no robot module is installed")?;
        let backends = self.launch_units(Section::Backend);
        let simulated = || backends.iter().filter(|unit| unit.name != HARDWARE_UNIT);
        let backend = backend
            .or_else(|| {
                let running = |name: &String| self.unit(name).is_some_and(live);
                let (unit, _) = stacks.iter().find(|(_, name)| running(name))?;
                Some(*unit)
            })
            .or_else(|| {
                let last = &last?.backend;
                simulated().find(|unit| unit.name == *last).copied()
            })
            .or_else(|| simulated().next().copied())
            .ok_or(if backends.is_empty() {
                "no backend module is installed"
            } else {
                "Select Hardware to start the real robot"
            })?;
        let mut plan = Plan {
            stops: stacks
                .into_iter()
                .filter(|(unit, name)| unit.name != backend.name || self.robot_of(name) != robot)
                .map(|(_, name)| name)
                .collect(),
            ..Plan::default()
        };
        plan.held.push(Command::Start {
            unit: backend.name.clone(),
            args: robot_arguments(backend, &robot),
        });
        for (unit, name) in self.robot_tools() {
            if instance(&name) != Some(&robot) {
                plan.tools.push(tool(unit, &robot));
                plan.stops.push(name);
            }
        }
        if !plan.stops.is_empty() {
            plan.starts.extend(self.keep_panel());
        }
        plan.robot = Some(robot);
        Ok(plan)
    }

    pub(super) fn robot_tools(&self) -> Vec<(&UnitSummary, String)> {
        self.launch_units(Section::Tools)
            .into_iter()
            .filter(|unit| unit.template)
            .flat_map(|unit| {
                self.on_units(unit)
                    .into_iter()
                    .map(move |name| (unit, name))
            })
            .collect()
    }

    pub(super) fn keep_panel(&self) -> Option<Command> {
        let holds = self.unit(PANEL_SESSION).is_some_and(|unit| !present(unit));
        (holds && self.is_on(PANEL_UNIT)).then(|| start(PANEL_SESSION.into()))
    }

    pub(super) fn stack_is_stopping(&self) -> bool {
        let tools = self.launch_units(Section::Tools);
        self.units().any(|unit| {
            instance(&unit.name).is_some()
                && status_of(unit) == Some(Status::Stopping)
                && !tools
                    .iter()
                    .any(|tool| unit.instance_of.as_deref() == Some(&tool.name))
        })
    }

    pub(super) fn apply(&mut self, plan: Plan) -> Vec<Command> {
        for command in plan.starts.iter().chain(&plan.held) {
            let Command::Start { unit, .. } = command else {
                continue;
            };
            if let Some(key) = request_key(command) {
                if unit.ends_with('@') {
                    self.launch.asked.insert(key.clone());
                }
                self.launch.expects.insert(key, true);
            }
        }
        for tool in &plan.tools {
            self.launch.expects.insert(tool.key.clone(), true);
        }
        for unit in plan.also_on {
            self.launch.expects.insert(unit, true);
        }
        let mut commands = plan.starts;
        let (mut after, mut failed) = (BTreeSet::new(), BTreeSet::new());
        for unit in plan.stops {
            if let Some(held) = self.launch.held.as_mut() {
                let before = held.starts.len();
                held.starts
                    .retain(|start| request_key(start).as_ref() != Some(&unit));
                if held.starts.len() < before {
                    self.launch.asked.remove(&unit);
                }
            }
            self.launch.tools.retain(|tool| tool.key != unit);
            if let Some(known) = self.unit(&unit).filter(|unit| present(unit)) {
                let names = if live(known) { &mut after } else { &mut failed };
                names.insert(unit.clone());
                self.launch.expects.insert(unit.clone(), false);
                commands.push(Command::Stop { unit });
            } else {
                self.launch.expects.remove(&unit);
            }
        }
        self.launch.tools.extend(plan.tools);
        if !plan.held.is_empty() {
            let held = self.launch.held.get_or_insert_default();
            held.after.extend(after);
            held.failed.extend(failed);
            held.starts.extend(plan.held);
        }
        self.say("Applying...", 60);
        commands.extend(self.settle(false));
        commands
    }

    /// The start known as `asked` runs as `unit`: follow that unit from now on, and start the
    /// tools waiting for the instance of this robot.
    pub(crate) fn started(&mut self, asked: &str, unit: &str) -> Vec<Command> {
        if !self.launch.asked.remove(asked) {
            return vec![];
        }
        if let Some(wanted) = self.launch.expects.remove(asked) {
            self.launch.expects.insert(unit.into(), wanted);
        }
        let instance = instance(unit).unwrap_or_default();
        let mut commands = vec![Command::Instances];
        for tool in std::mem::take(&mut self.launch.tools) {
            let start = tool.on(instance);
            self.launch.expects.remove(&tool.key);
            self.launch
                .expects
                .insert(format!("{}{instance}", tool.template), true);
            commands.push(start);
        }
        commands.extend(self.settle(false));
        commands
    }

    pub(crate) fn settle(&mut self, listed: bool) -> Vec<Command> {
        let mut commands = vec![];
        let stopping = self.stack_is_stopping();
        let still_up = |held: &Held| {
            let units = |names: &BTreeSet<String>, up: fn(&UnitSummary) -> bool| {
                names.iter().any(|name| self.unit(name).is_some_and(up))
            };
            stopping || units(&held.after, live) || units(&held.failed, present)
        };
        let clear = self
            .launch
            .held
            .as_ref()
            .is_some_and(|held| held.starts.is_empty() || held.is_free() || !still_up(held));
        if let Some(held) = self.launch.held.as_mut() {
            if !clear {
                held.listing = false;
            } else if held.starts.is_empty() || held.is_free() || listed {
                commands = std::mem::take(&mut held.starts);
                self.launch.held = None;
            } else if !held.listing {
                held.listing = true;
                commands.push(Command::List);
            }
        }
        if self.launch.expects.is_empty() {
            return commands;
        }
        let mut expects = std::mem::take(&mut self.launch.expects);
        expects.retain(|name, wanted| match (self.unit(name), *wanted) {
            (Some(unit), true) => !present(unit),
            (Some(unit), false) => live(unit),
            (None, wanted) => wanted,
        });
        self.launch.expects = expects;
        if self.launch.expects.is_empty() && self.launch.held.is_none() {
            self.say("Configuration Applied!", 2);
        }
        commands
    }
}
