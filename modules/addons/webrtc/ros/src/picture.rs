use openh264::formats::YUVSlices;
use zune_jpeg::JpegDecoder;
use zune_jpeg::zune_core::bytestream::ZCursor;
use zune_jpeg::zune_core::colorspace::ColorSpace;
use zune_jpeg::zune_core::options::DecoderOptions;

pub struct Picture {
    width: usize,
    height: usize,
    y: Vec<u8>,
    u: Vec<u8>,
    v: Vec<u8>,
}

impl Picture {
    pub fn from_jpeg(jpeg: &[u8]) -> Result<Self, String> {
        let options = DecoderOptions::default().jpeg_set_out_colorspace(ColorSpace::YCbCr);
        let mut decoder = JpegDecoder::new_with_options(ZCursor::new(jpeg), options);
        let pixels = decoder.decode().map_err(|e| e.to_string())?;
        let (width, height) = decoder.dimensions().ok_or("the image has no size")?;
        Self::from_full_range_ycbcr(&pixels, width, height)
    }

    pub fn from_full_range_ycbcr(
        pixels: &[u8],
        width: usize,
        height: usize,
    ) -> Result<Self, String> {
        let (even_width, even_height) = (width & !1, height & !1);
        if even_width == 0 || even_height == 0 || pixels.len() != width * height * 3 {
            return Err(format!("{width}x{height} is not a picture to encode"));
        }
        let luma: [u8; 256] = std::array::from_fn(|v| (16 + (v * 219 + 127) / 255) as u8);
        let chroma: [u8; 256] = std::array::from_fn(|v| (16 + (v * 224 + 127) / 255) as u8);
        let mut y = Vec::with_capacity(even_width * even_height);
        let mut u = Vec::with_capacity(even_width * even_height / 4);
        let mut v = Vec::with_capacity(even_width * even_height / 4);
        let stride = width * 3;
        for pair in pixels.chunks_exact(stride * 2).take(even_height / 2) {
            let (top, bottom) = pair.split_at(stride);
            for row in [top, bottom] {
                let pixels = row.as_chunks::<3>().0.iter().take(even_width);
                y.extend(pixels.map(|pixel| luma[usize::from(pixel[0])]));
            }
            for (a, b) in top.as_chunks::<6>().0.iter().zip(bottom.as_chunks::<6>().0) {
                let mean = |i: usize| {
                    let sum = [a[i], a[i + 3], b[i], b[i + 3]].map(usize::from);
                    chroma[(sum.iter().sum::<usize>() + 2) / 4]
                };
                u.push(mean(1));
                v.push(mean(2));
            }
        }
        Ok(Self {
            width: even_width,
            height: even_height,
            y,
            u,
            v,
        })
    }

    pub fn shrunk(&self, factor: usize) -> Self {
        let (width, height) = (self.width / factor / 2 * 2, self.height / factor / 2 * 2);
        Self {
            width,
            height,
            y: averaged(&self.y, self.width, factor, (width, height)),
            u: averaged(&self.u, self.width / 2, factor, (width / 2, height / 2)),
            v: averaged(&self.v, self.width / 2, factor, (width / 2, height / 2)),
        }
    }

    pub fn size(&self) -> (usize, usize) {
        (self.width, self.height)
    }

    pub fn planes(&self) -> YUVSlices<'_> {
        YUVSlices::new(
            (&self.y, &self.u, &self.v),
            self.size(),
            (self.width, self.width / 2, self.width / 2),
        )
    }
}

fn averaged(plane: &[u8], stride: usize, factor: usize, size: (usize, usize)) -> Vec<u8> {
    let (width, height) = size;
    let mut small = Vec::with_capacity(width * height);
    for rows in plane.chunks_exact(stride * factor).take(height) {
        let mut sums = vec![0_u32; width];
        for row in rows.chunks_exact(stride) {
            for (sum, pixels) in sums.iter_mut().zip(row.chunks_exact(factor)) {
                *sum += pixels.iter().map(|&p| u32::from(p)).sum::<u32>();
            }
        }
        let count = (factor * factor) as u32;
        small.extend(sums.iter().map(|sum| ((sum + count / 2) / count) as u8));
    }
    small
}
