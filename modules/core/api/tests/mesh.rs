use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use lucy_api::mesh::{Mesh, MeshEncoding, MeshError, from_service_payload};
use lucy_api::mesh_route::ENCODING_HEADER;
use lucy_api::robot::RobotLink;

const GLB: &[u8] = b"glTF\x02\x00\x00\x00binary";

#[test]
fn a_base64_glb_becomes_its_raw_bytes() {
    let mesh = from_service_payload("glb_base64", STANDARD.encode(GLB)).unwrap();
    assert_eq!(
        mesh,
        Mesh {
            encoding: MeshEncoding::Glb,
            bytes: GLB.to_vec()
        }
    );
}

#[test]
fn a_text_mesh_keeps_its_text() {
    let mesh = from_service_payload("utf8", "<COLLADA/>".into()).unwrap();
    assert_eq!(mesh.encoding, MeshEncoding::Utf8);
    assert_eq!(mesh.bytes, b"<COLLADA/>");
}

#[test]
fn an_unknown_encoding_is_an_error() {
    assert!(from_service_payload("png", String::new()).is_err());
}

#[test]
fn a_corrupt_payload_is_an_error() {
    assert!(from_service_payload("zlib_base64", "not base64!".into()).is_err());
}

async fn serve(link: RobotLink) -> String {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let address = listener.local_addr().unwrap();
    tokio::spawn(lucy_api::serve(listener, link));
    format!("http://{address}/robot/mesh")
}

async fn get(url: &str) -> (u16, Option<String>, Vec<u8>) {
    let url = url.strip_prefix("http://").unwrap();
    let (host, path) = url.split_once('/').unwrap();
    let mut stream = tokio::net::TcpStream::connect(host).await.unwrap();
    let request = format!("GET /{path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n");
    tokio::io::AsyncWriteExt::write_all(&mut stream, request.as_bytes())
        .await
        .unwrap();
    let mut raw = Vec::new();
    tokio::io::AsyncReadExt::read_to_end(&mut stream, &mut raw)
        .await
        .unwrap();
    let split = raw.windows(4).position(|w| w == b"\r\n\r\n").unwrap();
    let head = String::from_utf8_lossy(&raw[..split]).to_lowercase();
    let status = head[9..12].parse().unwrap();
    let encoding = head
        .lines()
        .find_map(|line| line.strip_prefix(&format!("{ENCODING_HEADER}: ")))
        .map(str::to_owned);
    (status, encoding, raw[split + 4..].to_vec())
}

#[tokio::test]
async fn the_route_answers_the_raw_mesh_with_its_encoding() {
    let (link, mut requests) = RobotLink::new();
    tokio::spawn(async move {
        while let Some(request) = requests.meshes.recv().await {
            assert_eq!(request.path, "package://arm/base.glb");
            assert_eq!(request.quality, "light");
            let _ = request.reply.send(Ok(Mesh {
                encoding: MeshEncoding::Glb,
                bytes: GLB.to_vec(),
            }));
        }
    });
    let url = serve(link).await;
    let (status, encoding, body) = get(&format!(
        "{url}?path=package%3A%2F%2Farm%2Fbase.glb&quality=light"
    ))
    .await;
    assert_eq!(status, 200);
    assert_eq!(encoding.as_deref(), Some("glb"));
    assert_eq!(body, GLB);
}

#[tokio::test]
async fn a_refused_mesh_is_not_found_and_a_silent_service_a_bad_gateway() {
    let (link, mut requests) = RobotLink::new();
    tokio::spawn(async move {
        while let Some(request) = requests.meshes.recv().await {
            let error = if request.path == "base.glb" {
                MeshError::NotFound("mesh not found: base.glb".into())
            } else {
                MeshError::Failed("/mesh/get did not answer".into())
            };
            let _ = request.reply.send(Err(error));
        }
    });
    let url = serve(link).await;
    let (status, _, body) = get(&format!("{url}?path=base.glb")).await;
    assert_eq!(status, 404);
    assert_eq!(body, b"mesh not found: base.glb");
    assert_eq!(get(&format!("{url}?path=slow.glb")).await.0, 502);
}

#[tokio::test]
async fn without_the_ros_link_meshes_are_unavailable() {
    let url = serve(lucy_api::loopback::loopback()).await;
    assert_eq!(get(&format!("{url}?path=base.glb")).await.0, 503);
}

async fn post_meshes(url: &str, body: &str, headers: &str) -> (String, Vec<u8>) {
    let host = url.strip_prefix("http://").unwrap().split('/').next();
    let host = host.unwrap();
    let mut stream = tokio::net::TcpStream::connect(host).await.unwrap();
    let request = format!(
        "POST /robot/meshes HTTP/1.0\r\nHost: {host}\r\ncontent-type: application/json\r\n{headers}content-length: {}\r\n\r\n{body}",
        body.len()
    );
    tokio::io::AsyncWriteExt::write_all(&mut stream, request.as_bytes())
        .await
        .unwrap();
    let mut raw = Vec::new();
    tokio::io::AsyncReadExt::read_to_end(&mut stream, &mut raw)
        .await
        .unwrap();
    let split = raw.windows(4).position(|w| w == b"\r\n\r\n").unwrap();
    let head = String::from_utf8_lossy(&raw[..split]).to_lowercase();
    (head, raw[split + 4..].to_vec())
}

#[tokio::test]
async fn the_stream_keeps_the_asked_order_and_marks_a_missing_mesh() {
    let (link, mut requests) = RobotLink::new();
    tokio::spawn(async move {
        while let Some(request) = requests.meshes.recv().await {
            assert_eq!(request.quality, "light");
            tokio::spawn(async move {
                let delay = if request.path == "slow" { 50 } else { 0 };
                tokio::time::sleep(std::time::Duration::from_millis(delay)).await;
                let _ = request.reply.send(match request.path.as_str() {
                    "gone" => Err(MeshError::NotFound("mesh not found: gone".into())),
                    path => Ok(Mesh {
                        encoding: MeshEncoding::Glb,
                        bytes: path.as_bytes().to_vec(),
                    }),
                });
            });
        }
    });
    let url = serve(link).await;
    let body = r#"{"paths": ["slow", "gone", "b"], "quality": "light"}"#;
    let (head, frames) = post_meshes(&url, body, "").await;
    assert!(head.contains(" 200 "), "{head}");
    assert_eq!(frames, b"\x01\x04\0\0\0slow\0\0\0\0\0\x01\x01\0\0\0b");

    let (head, packed) = post_meshes(&url, body, "accept-encoding: gzip\r\n").await;
    assert!(head.contains("content-encoding: gzip"), "{head}");
    assert_eq!(packed[..2], [0x1f, 0x8b]);
}

#[tokio::test]
async fn without_the_ros_link_the_stream_is_unavailable() {
    let url = serve(lucy_api::loopback::loopback()).await;
    let (head, _) = post_meshes(&url, r#"{"paths": ["base.glb"]}"#, "").await;
    assert!(head.contains(" 503 "), "{head}");
}
