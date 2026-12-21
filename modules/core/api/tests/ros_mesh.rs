#![cfg(feature = "ros")]

use std::time::Duration;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use futures_util::StreamExt;
use lucy_api::mesh::MeshError;
use lucy_api::ros_node::NodeHandle;
use r2r::lucy_msgs::srv::GetMesh;
use r2r::{Node, QosProfile};

const GLB: &[u8] = b"glTF\x02\x00\x00\x00binary";

fn spawn_fake_mesh_service() -> NodeHandle {
    let mut node = Node::create(r2r::Context::create().unwrap(), "fake_meshes", "").unwrap();
    let mut service = node
        .create_service::<GetMesh::Service>("/mesh/get", QosProfile::services_default())
        .unwrap();
    tokio::spawn(async move {
        while let Some(request) = service.next().await {
            let found = request.message.path == "package://arm/base.glb"
                && request.message.quality == "light";
            let _ = request.respond(GetMesh::Response {
                success: found,
                message: if found {
                    String::new()
                } else {
                    "mesh not found".into()
                },
                encoding: "glb_base64".into(),
                data: if found {
                    STANDARD.encode(GLB)
                } else {
                    String::new()
                },
            });
        }
    });
    NodeHandle::spin(node)
}

async fn fetch(link: &lucy_api::robot::RobotLink, path: &str) -> Result<Vec<u8>, MeshError> {
    let (reply, answer) = tokio::sync::oneshot::channel();
    link.meshes
        .send(lucy_api::mesh::MeshRequest {
            path: path.into(),
            quality: "light".into(),
            reply,
        })
        .unwrap_or_else(|_| panic!("the ROS link dropped its mesh requests"));
    answer.await.unwrap().map(|mesh| mesh.bytes)
}

#[tokio::test(flavor = "multi_thread")]
async fn a_mesh_comes_back_from_the_mesh_service_as_raw_bytes() {
    let service = spawn_fake_mesh_service();
    let ros = lucy_api::ros_link::start().unwrap();
    let link = ros.link;
    let bytes = tokio::time::timeout(Duration::from_secs(10), async {
        loop {
            match fetch(&link, "package://arm/base.glb").await {
                Ok(bytes) => return bytes,
                Err(_) => tokio::time::sleep(Duration::from_millis(200)).await,
            }
        }
    })
    .await
    .expect("/mesh/get never answered");
    assert_eq!(bytes, GLB);
    assert_eq!(
        fetch(&link, "package://arm/missing.glb").await,
        Err(MeshError::NotFound("mesh not found".into()))
    );
    ros.node.stop().await;
    service.stop().await;
}
