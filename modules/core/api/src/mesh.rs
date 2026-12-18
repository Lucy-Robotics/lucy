use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use tokio::sync::oneshot;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MeshEncoding {
    Glb,
    Zlib,
    Utf8,
}

impl MeshEncoding {
    pub fn name(self) -> &'static str {
        match self {
            Self::Glb => "glb",
            Self::Zlib => "zlib",
            Self::Utf8 => "utf8",
        }
    }

    pub fn content_type(self) -> &'static str {
        match self {
            Self::Glb => "model/gltf-binary",
            Self::Zlib => "application/zlib",
            Self::Utf8 => "text/plain; charset=utf-8",
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
pub struct Mesh {
    pub encoding: MeshEncoding,
    pub bytes: Vec<u8>,
}

#[derive(Debug, PartialEq, Eq)]
pub enum MeshError {
    NotFound(String),
    Failed(String),
}

pub struct MeshRequest {
    pub path: String,
    pub quality: String,
    pub reply: oneshot::Sender<Result<Mesh, MeshError>>,
}

pub fn from_service_payload(encoding: &str, data: String) -> Result<Mesh, String> {
    let (encoding, bytes) = match encoding {
        "glb_base64" => (MeshEncoding::Glb, decode_base64(&data)?),
        "zlib_base64" => (MeshEncoding::Zlib, decode_base64(&data)?),
        "utf8" => (MeshEncoding::Utf8, data.into_bytes()),
        other => return Err(format!("unknown mesh encoding '{other}'")),
    };
    Ok(Mesh { encoding, bytes })
}

fn decode_base64(data: &str) -> Result<Vec<u8>, String> {
    STANDARD
        .decode(data)
        .map_err(|e| format!("mesh payload is not base64: {e}"))
}
