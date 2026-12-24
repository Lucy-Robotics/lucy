use super::*;
use crate::catalog::unit_label;

impl App {
    pub(crate) fn remember_robot(&mut self) {
        let running = self
            .stacks()
            .into_iter()
            .find(|(_, name)| self.unit(name).is_some_and(live))
            .map(|(unit, name)| LastRobot {
                backend: unit.name.clone(),
                robot: self.robot_of(&name),
            });
        if running.is_some() && running != self.launch.last {
            self.launch.last = running;
            self.launch.last_changed = true;
        }
    }

    pub(crate) fn autostart(&mut self) -> Vec<Command> {
        if std::mem::replace(&mut self.launch.autostarted, true) || !self.stacks().is_empty() {
            return vec![];
        }
        let Some(LastRobot { backend, robot }) = self.launch.last.clone() else {
            return vec![];
        };
        if backend == HARDWARE_UNIT {
            let message = format!(
                "Select Hardware to start {} again",
                self.robot_label(&robot)
            );
            self.say(message, 10);
            return vec![];
        }
        let is_installed = self.robots().contains(&robot.as_str());
        let backend = self
            .launch_units(Section::Backend)
            .into_iter()
            .find(|unit| unit.name == backend)
            .ok_or(unit_label(&backend))
            .and_then(|unit| is_installed.then_some(unit).ok_or(self.robot_label(&robot)));
        let planned = match backend {
            Ok(backend) => self.plan_stack(Some(backend), Some(&robot)),
            Err(missing) => Err(format!("{missing} is no longer installed")),
        };
        match planned {
            Ok(plan) => {
                let commands = self.apply(plan);
                self.say("Starting your saved launch configuration...", 5);
                commands
            }
            Err(error) => {
                self.warn(error, 10);
                vec![]
            }
        }
    }
}
