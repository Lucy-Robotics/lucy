use lucy_api::robot::RobotLink;
use tokio::io::{AsyncReadExt, AsyncWriteExt};

async fn get_description(link: &RobotLink, headers: &str) -> (String, Vec<u8>) {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(lucy_api::serve(listener, link.clone()));
    let mut stream = tokio::net::TcpStream::connect(address).await.unwrap();
    let request = format!("GET /robot/description HTTP/1.0\r\n{headers}\r\n");
    stream.write_all(request.as_bytes()).await.unwrap();
    let mut raw = Vec::new();
    stream.read_to_end(&mut raw).await.unwrap();
    let split = raw.windows(4).position(|w| w == b"\r\n\r\n").unwrap();
    let head = String::from_utf8_lossy(&raw[..split]).to_lowercase();
    (head, raw[split + 4..].to_vec())
}

#[tokio::test]
async fn the_description_is_served_compressed_once_the_robot_published_it() {
    let link = lucy_api::loopback::loopback();
    let (head, _) = get_description(&link, "").await;
    assert!(head.contains(" 404 "), "{head}");

    let urdf = format!("<robot>{}</robot>", "<link/>".repeat(500));
    link.description.send_replace(urdf.clone());
    let (_, body) = get_description(&link, "").await;
    assert_eq!(body, urdf.as_bytes());

    let (head, packed) = get_description(&link, "accept-encoding: gzip\r\n").await;
    assert!(head.contains("content-encoding: gzip"), "{head}");
    assert!(packed.len() < urdf.len() / 10, "{} bytes", packed.len());
}
