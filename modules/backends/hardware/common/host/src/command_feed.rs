use std::time::{Duration, Instant};

const POLL: Duration = Duration::from_micros(250);

/// Follows the commands the controller publishes under the `command_seq` seqlock.
#[derive(Debug, Default)]
pub struct CommandFeed {
    taken: u64,
}

impl CommandFeed {
    pub fn starting_after(seq: u64) -> Self {
        Self { taken: seq }
    }

    fn is_new(&self, seq: u64) -> bool {
        seq.is_multiple_of(2) && seq != self.taken
    }

    pub fn take(&mut self, seq: u64) -> bool {
        let new = self.is_new(seq);
        if new {
            self.taken = seq;
        }
        new
    }

    pub fn wait_until(&self, deadline: Instant, mut seq: impl FnMut() -> u64) -> bool {
        loop {
            if self.is_new(seq()) {
                return true;
            }
            if Instant::now() >= deadline {
                return false;
            }
            std::thread::sleep(POLL);
        }
    }
}
