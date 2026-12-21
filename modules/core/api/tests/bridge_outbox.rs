use std::sync::Arc;

use lucy_api::bridge::outbox::{QUEUED_TOPIC_BYTES, outbox};

fn topic_message(bytes: usize) -> Arc<str> {
    "x".repeat(bytes).into()
}

#[tokio::test]
async fn a_socket_behind_skips_topic_messages_until_it_has_written() {
    let (_replies, topics, mut outbox) = outbox(4);
    let half = QUEUED_TOPIC_BYTES / 2;
    assert!(topics.offer(topic_message(half)));
    assert!(topics.offer(topic_message(half)));
    assert!(
        topics.offer(topic_message(half)),
        "a skipped message still reports the socket open"
    );

    let written = outbox.next().await.unwrap();
    assert_eq!(written.text.len(), half);
    assert!(
        topics.offer(topic_message(half)),
        "bytes stay counted while being written"
    );
    drop(written);
    assert!(topics.offer(topic_message(half)));
    outbox.next().await.unwrap();
    outbox.next().await.unwrap();
    assert!(
        tokio::time::timeout(std::time::Duration::from_millis(50), outbox.next())
            .await
            .is_err(),
        "the message offered while the budget was full was skipped"
    );
}

#[tokio::test]
async fn a_message_bigger_than_the_budget_passes_once_the_socket_has_caught_up() {
    let (_replies, topics, mut outbox) = outbox(4);
    assert!(topics.offer(topic_message(QUEUED_TOPIC_BYTES * 2)));
    assert_eq!(
        outbox.next().await.unwrap().text.len(),
        QUEUED_TOPIC_BYTES * 2
    );
}

#[tokio::test]
async fn replies_go_out_before_queued_topic_messages() {
    let (replies, topics, mut outbox) = outbox(4);
    topics.offer(topic_message(10));
    replies.send("reply".into()).await.unwrap();
    assert_eq!(outbox.next().await.unwrap().text, "reply");
    assert_eq!(outbox.next().await.unwrap().text.len(), 10);
}

#[tokio::test]
async fn offering_to_a_closed_socket_reports_it_gone() {
    let (_replies, topics, outbox) = outbox(4);
    drop(outbox);
    assert!(!topics.offer(topic_message(10)));
}
