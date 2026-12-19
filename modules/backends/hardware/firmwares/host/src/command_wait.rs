/// Waits until a whole new command is published. `pause` sleeps a little, false once time is up.
pub fn wait_for_command(
    last_seq: u64,
    mut seq: impl FnMut() -> u64,
    mut pause: impl FnMut() -> bool,
) -> bool {
    loop {
        let now = seq();
        if now.is_multiple_of(2) && now != last_seq {
            return true;
        }
        if !pause() {
            return false;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn wait(seqs: &[u64]) -> (bool, usize) {
        let mut pauses = 0;
        let mut reads = seqs.iter().copied();
        let found = wait_for_command(
            4,
            || reads.next().unwrap_or(4),
            || {
                pauses += 1;
                pauses < 8
            },
        );
        (found, pauses)
    }

    #[test]
    fn wakes_as_soon_as_the_command_is_whole() {
        assert_eq!(wait(&[4, 4, 5, 6]), (true, 3));
    }

    #[test]
    fn a_command_published_during_the_tick_is_taken_at_once() {
        assert_eq!(wait(&[6]), (true, 0));
    }

    #[test]
    fn gives_up_when_no_command_comes() {
        assert_eq!(wait(&[4]), (false, 8));
    }
}
