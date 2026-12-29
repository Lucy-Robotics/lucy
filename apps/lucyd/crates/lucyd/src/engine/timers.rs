use std::time::{Duration, SystemTime};

use lucyd_proto::ActiveState;

use super::runtime::arm;
use super::Engine;
use crate::fsm::{Action, Event};
use crate::timer::{self, Trigger};
use crate::unit::TimerDef;

impl Engine {
    /// Tells every active timer that `target` went up or down.
    pub(super) fn notify_timers(&mut self, target: &str) {
        let Some(unit) = self.units.get(target) else {
            return;
        };
        let event = match unit.state.public() {
            ActiveState::Active => Event::TargetActive,
            ActiveState::Inactive | ActiveState::Failed => Event::TargetInactive,
            ActiveState::Activating | ActiveState::Deactivating => return,
        };
        let timers: Vec<String> = self
            .units
            .iter()
            .filter(|(_, unit)| {
                unit.def
                    .timer
                    .as_ref()
                    .is_some_and(|timer| timer.unit.to_string() == target)
            })
            .map(|(name, _)| name.clone())
            .collect();
        for timer in timers {
            self.deliver(&timer, event.clone());
        }
    }

    pub(super) fn perform_timer(&mut self, name: &str, action: Action) {
        let Some(timer) = self.units.get(name).and_then(|unit| unit.def.timer.clone()) else {
            return;
        };
        match action {
            Action::Disarm => self.disarm(name),
            Action::ArmInitial => {
                let target = self.units.get(&timer.unit.to_string());
                let target = target.map_or(ActiveState::Inactive, |unit| unit.state.public());
                self.arm_trigger(name, timer::initial(&timer, target));
            }
            Action::ArmAfterActive => self.arm_trigger(name, timer.on_unit_active),
            Action::ArmAfterInactive => self.arm_trigger(name, timer.on_unit_inactive),
            Action::Fire => self.fire(name, &timer),
            _ => {}
        }
    }

    /// Replaces the pending trigger, if any; without a delay the pending one is kept.
    fn arm_trigger(&mut self, name: &str, delay: Option<Duration>) {
        let Some(delay) = delay else {
            return;
        };
        let inputs = self.inputs.clone();
        let Some(unit) = self.units.get_mut(name) else {
            return;
        };
        unit.generation += 1;
        unit.next_fire = Some(SystemTime::now() + delay);
        arm(inputs, name, unit.generation, delay, Event::Elapsed);
    }

    fn disarm(&mut self, name: &str) {
        if let Some(unit) = self.units.get_mut(name) {
            unit.generation += 1;
            unit.next_fire = None;
        }
    }

    fn fire(&mut self, name: &str, timer: &TimerDef) {
        let target = timer.unit.to_string();
        if let Some(unit) = self.units.get_mut(name) {
            unit.next_fire = None;
        }
        let decision = self.units.get(&target).map_or(Trigger::Start, |unit| {
            timer::trigger(unit.def.kind, &unit.state)
        });
        let outcome = match decision {
            Trigger::Start => self.start(&target, vec![]).map(|_| ()),
            Trigger::Restart => self.accepting().map(|_| self.scheduler.restart(&target)),
            Trigger::Skip => Ok(()),
        };
        let note = match (&outcome, decision) {
            (Err(error), _) => format!("lucyd: cannot start {target}: {error}"),
            (Ok(()), Trigger::Skip) => format!("lucyd: {target} is busy, skipped"),
            (Ok(()), _) => format!("lucyd: started {target}"),
        };
        if let Some(unit) = self.units.get(name) {
            unit.log.push(note);
        }
        if outcome.is_err() || decision == Trigger::Skip {
            self.arm_trigger(name, timer::retry(timer));
        }
    }
}
