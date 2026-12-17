const HEADER_LEN: usize = 4 + 8 + 2 + 2;

#[derive(Debug, Clone, PartialEq)]
pub struct JointFrame {
    pub seq: u32,
    pub t_us: u64,
    pub duration_ms: u16,
    pub joints: Vec<f32>,
}

#[derive(Debug, PartialEq)]
pub enum FrameError {
    TooShort,
    LengthMismatch,
}

impl JointFrame {
    pub fn encode(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(HEADER_LEN + 4 * self.joints.len());
        out.extend_from_slice(&self.seq.to_le_bytes());
        out.extend_from_slice(&self.t_us.to_le_bytes());
        out.extend_from_slice(&self.duration_ms.to_le_bytes());
        out.extend_from_slice(&(self.joints.len() as u16).to_le_bytes());
        for joint in &self.joints {
            out.extend_from_slice(&joint.to_le_bytes());
        }
        out
    }

    pub fn decode(bytes: &[u8]) -> Result<Self, FrameError> {
        let header = bytes.get(..HEADER_LEN).ok_or(FrameError::TooShort)?;
        let count = u16::from_le_bytes([header[14], header[15]]) as usize;
        let body = &bytes[HEADER_LEN..];
        if body.len() != 4 * count {
            return Err(FrameError::LengthMismatch);
        }
        Ok(Self {
            seq: u32::from_le_bytes(header[0..4].try_into().unwrap()),
            t_us: u64::from_le_bytes(header[4..12].try_into().unwrap()),
            duration_ms: u16::from_le_bytes([header[12], header[13]]),
            joints: body
                .as_chunks::<4>()
                .0
                .iter()
                .map(|c| f32::from_le_bytes(*c))
                .collect(),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn frame() -> JointFrame {
        JointFrame {
            seq: 7,
            t_us: 123_456_789,
            duration_ms: 50,
            joints: vec![0.1, -1.5, 3.0],
        }
    }

    #[test]
    fn decode_returns_the_encoded_frame() {
        assert_eq!(JointFrame::decode(&frame().encode()), Ok(frame()));
    }

    #[test]
    fn a_six_joint_frame_is_forty_bytes() {
        let six = JointFrame {
            joints: vec![0.0; 6],
            ..frame()
        };
        assert_eq!(six.encode().len(), 40);
    }

    #[test]
    fn decode_rejects_a_truncated_header() {
        assert_eq!(JointFrame::decode(&[0; 5]), Err(FrameError::TooShort));
    }

    #[test]
    fn decode_rejects_a_body_shorter_than_its_joint_count() {
        let mut bytes = frame().encode();
        bytes.pop();
        assert_eq!(JointFrame::decode(&bytes), Err(FrameError::LengthMismatch));
    }
}
