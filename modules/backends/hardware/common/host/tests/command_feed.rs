use std::time::{Duration, Instant};

use host::command_feed::CommandFeed;

fn soon() -> Instant {
    Instant::now() + Duration::from_secs(5)
}

#[test]
fn a_command_is_taken_once() {
    let mut feed = CommandFeed::starting_after(4);
    assert!(!feed.take(4));
    assert!(feed.take(6));
    assert!(!feed.take(6));
}

#[test]
fn a_command_being_written_is_left_for_later() {
    let mut feed = CommandFeed::starting_after(4);
    assert!(!feed.take(5));
    assert!(feed.take(6));
}

#[test]
fn waiting_ends_once_the_command_is_whole() {
    let mut published = [4, 4, 5, 6, 8].into_iter();
    assert!(CommandFeed::starting_after(4).wait_until(soon(), || published.next().unwrap()));
    assert_eq!(published.next(), Some(8));
}

#[test]
fn a_command_published_before_the_wait_ends_it_even_past_the_deadline() {
    assert!(CommandFeed::starting_after(4).wait_until(Instant::now(), || 6));
}

#[test]
fn waiting_gives_up_at_the_deadline() {
    let deadline = Instant::now() + Duration::from_millis(2);
    assert!(!CommandFeed::starting_after(4).wait_until(deadline, || 4));
    assert!(Instant::now() >= deadline);
}
