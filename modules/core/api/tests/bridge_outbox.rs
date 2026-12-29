use std::time::Duration;

use axum::extract::ws::Message;
use lucy_api::bridge::outbox::{QUEUED_TOPIC_BYTES, outbox};

fn topic_message(tag: char, bytes: usize) -> Message {
    tag.to_string().repeat(bytes).into()
}

fn tag(message: &Message) -> char {
    message.to_text().unwrap().chars().next().unwrap()
}

#[tokio::test]
async fn a_socket_behind_drops_its_oldest_topic_messages() {
    let (_replies, topics, mut outbox) = outbox(4);
    let half = QUEUED_TOPIC_BYTES / 2;
    for t in ['a', 'b', 'c'] {
        assert!(topics.offer(topic_message(t, half)));
    }
    assert_eq!(tag(&outbox.next().await.unwrap()), 'b');
    assert_eq!(tag(&outbox.next().await.unwrap()), 'c');
    assert!(
        tokio::time::timeout(Duration::from_millis(50), outbox.next())
            .await
            .is_err()
    );
}

#[tokio::test]
async fn a_message_bigger_than_the_budget_still_goes_out_alone() {
    let (_replies, topics, mut outbox) = outbox(4);
    topics.offer(topic_message('a', 10));
    topics.offer(topic_message('b', QUEUED_TOPIC_BYTES * 2));
    let written = outbox.next().await.unwrap();
    assert_eq!(
        (tag(&written), written.to_text().unwrap().len()),
        ('b', QUEUED_TOPIC_BYTES * 2)
    );
}

#[tokio::test]
async fn replies_go_out_before_queued_topic_messages() {
    let (replies, topics, mut outbox) = outbox(4);
    topics.offer(topic_message('t', 10));
    replies.send("reply".into()).await.unwrap();
    assert_eq!(outbox.next().await.unwrap(), Message::from("reply"));
    assert_eq!(tag(&outbox.next().await.unwrap()), 't');
}

#[tokio::test]
async fn a_waiting_socket_wakes_on_the_next_topic_message() {
    let (_replies, topics, mut outbox) = outbox(4);
    let waiting = tokio::spawn(async move { outbox.next().await });
    tokio::time::sleep(Duration::from_millis(20)).await;
    topics.offer(topic_message('t', 10));
    let written = tokio::time::timeout(Duration::from_secs(1), waiting)
        .await
        .unwrap()
        .unwrap();
    assert_eq!(tag(&written.unwrap()), 't');
}

#[tokio::test]
async fn offering_to_a_closed_socket_reports_it_gone() {
    let (_replies, topics, outbox) = outbox(4);
    drop(outbox);
    assert!(!topics.offer(topic_message('t', 10)));
}
