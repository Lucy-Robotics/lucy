use futures_util::{Stream, StreamExt};
use lucy_api::ros_node::NodeHandle;
use lucy_webrtc::peer::{self, Jpeg};
use r2r::lucy_msgs::srv::WebRtcOffer;
use r2r::sensor_msgs::msg::CompressedImage;
use r2r::{Context, Node, QosProfile};
use tokio::sync::watch;

const OFFER_SERVICE: &str = "/lucy/webrtc/offer";

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    str0m::crypto::from_feature_flags().install_process_default();
    let mut node = Node::create(Context::create()?, "lucy_webrtc", "")?;
    let mut offers =
        node.create_service::<WebRtcOffer::Service>(OFFER_SERVICE, QosProfile::services_default())?;
    let node = NodeHandle::spin(node);
    while let Some(request) = offers.next().await {
        let node = node.clone();
        tokio::spawn(async move {
            let offer = request.message.clone();
            let response = match open(&node, offer).await {
                Ok(answer) => WebRtcOffer::Response {
                    success: true,
                    answer,
                    message: String::new(),
                },
                Err(message) => WebRtcOffer::Response {
                    success: false,
                    answer: String::new(),
                    message,
                },
            };
            let _ = request.respond(response);
        });
    }
    Ok(())
}

async fn open(node: &NodeHandle, request: WebRtcOffer::Request) -> Result<String, String> {
    let topic = request.topic;
    let images = node
        .run(move |node| node.subscribe::<CompressedImage>(&topic, QosProfile::sensor_data()))
        .await
        .ok_or("the ROS node stopped")?
        .map_err(|e| e.to_string())?;
    let (latest, frames) = watch::channel(None);
    let answer = peer::answer(&request.offer, frames).await?;
    tokio::spawn(keep_latest(images, latest));
    Ok(answer)
}

async fn keep_latest(
    mut images: impl Stream<Item = CompressedImage> + Unpin,
    latest: watch::Sender<Option<Jpeg>>,
) {
    loop {
        tokio::select! {
            image = images.next() => match image {
                Some(image) => { latest.send_replace(Some(Jpeg::new(image.data))); }
                None => return,
            },
            _ = latest.closed() => return,
        }
    }
}
