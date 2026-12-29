use lucy_api::frame::*;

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

#[test]
fn decode_rejects_a_nan_position() {
    let nan = JointFrame {
        joints: vec![0.0, f32::NAN],
        ..frame()
    };
    assert_eq!(
        JointFrame::decode(&nan.encode()),
        Err(FrameError::NotFinite)
    );
}
