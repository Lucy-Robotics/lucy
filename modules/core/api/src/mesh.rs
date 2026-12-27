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

    pub fn tag(self) -> u8 {
        match self {
            Self::Glb => 1,
            Self::Zlib => 2,
            Self::Utf8 => 3,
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

pub const MISSING_TAG: u8 = 0;

pub fn stream_frame(mesh: Option<Mesh>) -> Vec<u8> {
    let (tag, bytes) = mesh.map_or((MISSING_TAG, Vec::new()), |m| (m.encoding.tag(), m.bytes));
    let mut frame = Vec::with_capacity(5 + bytes.len());
    frame.push(tag);
    frame.extend((bytes.len() as u32).to_le_bytes());
    frame.extend(bytes);
    frame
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
