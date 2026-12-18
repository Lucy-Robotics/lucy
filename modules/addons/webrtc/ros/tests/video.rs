use std::time::Duration;

use lucy_webrtc::encoder::{VideoEncoder, shrink_for};
use lucy_webrtc::picture::Picture;
use openh264::decoder::Decoder;
use openh264::formats::YUVSource;

const WIDTH: usize = 320;
const HEIGHT: usize = 240;

fn noisy(step: usize) -> Picture {
    let mut seed = step as u32 + 1;
    let pixels: Vec<u8> = (0..WIDTH * HEIGHT * 3)
        .map(|_| {
            seed ^= seed << 13;
            seed ^= seed >> 17;
            seed ^= seed << 5;
            (seed >> 24) as u8
        })
        .collect();
    Picture::from_full_range_ycbcr(&pixels, WIDTH, HEIGHT).unwrap()
}

fn kilobits_per_second(target_bps: u32) -> u32 {
    let mut encoder = VideoEncoder::default();
    let mut bytes = 0;
    for step in 0..120 {
        let at = Duration::from_millis(step as u64 * 33);
        let data = encoder.encode(&noisy(step), at, target_bps, false).unwrap();
        if step >= 60 {
            bytes += data.len();
        }
    }
    (bytes * 8 / 2000) as u32
}

#[test]
fn black_and_white_become_the_limits_of_video_range() {
    let mut pixels = vec![128; 4 * 2 * 3];
    for (i, pixel) in pixels.as_chunks_mut::<3>().0.iter_mut().enumerate() {
        pixel[0] = if i % 2 == 0 { 0 } else { 255 };
    }
    let picture = Picture::from_full_range_ycbcr(&pixels, 4, 2).unwrap();
    let planes = picture.planes();
    assert_eq!(&planes.y()[..4], [16, 235, 16, 235]);
    assert_eq!(planes.u(), [128, 128]);
}

#[test]
fn an_odd_picture_loses_its_last_row_and_column() {
    let picture = Picture::from_full_range_ycbcr(&[50; 5 * 3 * 3], 5, 3).unwrap();
    assert_eq!(picture.size(), (4, 2));
}

#[test]
fn a_frame_that_is_not_a_jpeg_is_an_error() {
    assert!(Picture::from_jpeg(b"not a jpeg").is_err());
    assert!(Picture::from_full_range_ycbcr(&[0; 3], 1, 1).is_err());
}

#[test]
fn the_encoded_video_decodes_to_the_same_size() {
    let mut encoder = VideoEncoder::default();
    let data = encoder
        .encode(&noisy(0), Duration::ZERO, 2_000_000, true)
        .unwrap();
    let mut decoder = Decoder::new().unwrap();
    let decoded = decoder.decode(&data).unwrap().unwrap();
    assert_eq!(decoded.dimensions(), (WIDTH, HEIGHT));
}

#[test]
fn a_lower_target_sends_less() {
    let (high, low) = (kilobits_per_second(3_000_000), kilobits_per_second(400_000));
    assert!(low * 2 < high, "{low} kbit/s against {high} kbit/s");
}

#[test]
fn a_slow_network_gets_a_smaller_picture_that_grows_back_with_a_margin() {
    let hd = (1280, 720);
    assert_eq!(shrink_for(hd, 2_000_000, 0), 0);
    assert_eq!(shrink_for(hd, 1_000_000, 0), 1);
    assert_eq!(shrink_for(hd, 200_000, 0), 2);
    assert_eq!(shrink_for(hd, 1_300_000, 1), 1);
    assert_eq!(shrink_for(hd, 1_900_000, 1), 0);
}

#[test]
fn a_changed_size_starts_with_a_picture_that_decodes_alone() {
    let mut encoder = VideoEncoder::default();
    encoder
        .encode(&noisy(0), Duration::ZERO, 2_000_000, false)
        .unwrap();
    let at = Duration::from_millis(33);
    let small = encoder.encode(&noisy(1), at, 50_000, false).unwrap();
    let mut decoder = Decoder::new().unwrap();
    let decoded = decoder.decode(&small).unwrap().unwrap();
    assert_eq!(decoded.dimensions(), (WIDTH / 2, HEIGHT / 2));
}

#[test]
fn a_shrunk_picture_averages_its_pixels() {
    let mut pixels = vec![128; 8 * 4 * 3];
    for (i, pixel) in pixels.as_chunks_mut::<3>().0.iter_mut().enumerate() {
        pixel[0] = if i % 2 == 0 { 0 } else { 255 };
    }
    let small = Picture::from_full_range_ycbcr(&pixels, 8, 4)
        .unwrap()
        .shrunk(2);
    assert_eq!(small.size(), (4, 2));
    assert!(small.planes().y().iter().all(|&y| y == 126));
}
