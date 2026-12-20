from __future__ import annotations

import struct

from lucy_config_pipeline.core.pipeline import uf2
import pytest


def make_elf(segments, machine=uf2.EM_ARM, elf_class=1):
    phoff = 0x34
    header = bytearray(phoff)
    header[:4] = b"\x7fELF"
    header[4] = elf_class
    header[5] = 1
    struct.pack_into("<H", header, 0x12, machine)
    struct.pack_into("<I", header, 0x1C, phoff)
    struct.pack_into("<HH", header, 0x2A, 32, len(segments))
    table = bytearray()
    payload = bytearray()
    data_start = phoff + 32 * len(segments)
    for paddr, data in segments:
        table += struct.pack(
            "<IIIIIIII",
            uf2.PT_LOAD,
            data_start + len(payload),
            paddr,
            paddr,
            len(data),
            len(data),
            5,
            4,
        )
        payload += data
    return bytes(header + table + payload)


def blocks_of(image):
    assert len(image) % uf2.BLOCK_SIZE == 0
    for start in range(0, len(image), uf2.BLOCK_SIZE):
        yield image[start : start + uf2.BLOCK_SIZE]


def test_every_block_is_512_bytes_with_the_uf2_magics_and_the_rp2040_family():
    image = uf2.elf_to_uf2(make_elf([(uf2.FLASH_START, bytes(range(256)) * 3)]))
    for block in blocks_of(image):
        start0, start1, flags, _, _, _, _, family = struct.unpack_from("<8I", block)
        assert (start0, start1) == (uf2.MAGIC_START0, uf2.MAGIC_START1)
        assert flags == uf2.FLAG_FAMILY_ID
        assert family == uf2.RP2040_FAMILY_ID
        assert struct.unpack_from("<I", block, 508)[0] == uf2.MAGIC_END


def read_blocks(image):
    seen = []
    for block in blocks_of(image):
        _, _, _, address, size, number, total, _ = struct.unpack_from("<8I", block)
        seen.append((address, size, number, total, block[32 : 32 + size]))
    return seen


def test_the_image_is_cut_in_full_256_byte_blocks_numbered_in_order():
    data = bytes(i % 251 for i in range(600))
    seen = read_blocks(uf2.elf_to_uf2(make_elf([(uf2.FLASH_START, data)])))
    assert [(a, s, n, t) for a, s, n, t, _ in seen] == [
        (uf2.FLASH_START, 256, 0, 3),
        (uf2.FLASH_START + 256, 256, 1, 3),
        (uf2.FLASH_START + 512, 256, 2, 3),
    ]
    assert b"".join(d for *_, d in seen) == data + bytes(768 - len(data))


def test_a_segment_that_starts_inside_a_page_is_merged_into_aligned_blocks():
    boot2 = bytes([1]) * 256
    vectors = bytes([2]) * 192
    text = bytes([3]) * 300
    elf = make_elf(
        [
            (uf2.FLASH_START, boot2),
            (uf2.FLASH_START + 0x100, vectors),
            (uf2.FLASH_START + 0x1C0, text),
        ]
    )
    seen = read_blocks(uf2.elf_to_uf2(elf))
    assert all(size == 256 and address % 256 == 0 for address, size, *_ in seen)
    assert [address for address, *_ in seen] == [
        uf2.FLASH_START,
        uf2.FLASH_START + 0x100,
        uf2.FLASH_START + 0x200,
    ]
    flat = b"".join(data for *_, data in seen)
    assert flat[0x100:0x1C0] == vectors
    assert flat[0x1C0 : 0x1C0 + 300] == text
    assert flat[0x1C0 + 300 :] == bytes(len(flat) - 0x1C0 - 300)


def test_untouched_pages_between_segments_are_not_emitted():
    low = (uf2.FLASH_START, b"a" * 256)
    high = (uf2.FLASH_START + 0x1000, b"b" * 256)
    seen = read_blocks(uf2.elf_to_uf2(make_elf([low, high])))
    assert [address for address, *_ in seen] == [
        uf2.FLASH_START,
        uf2.FLASH_START + 0x1000,
    ]


def test_segments_are_written_in_address_order():
    low = (uf2.FLASH_START, b"a" * 256)
    high = (uf2.FLASH_START + 0x1000, b"b" * 256)
    image = uf2.elf_to_uf2(make_elf([high, low]))
    addresses = [struct.unpack_from("<I", b, 12)[0] for b in blocks_of(image)]
    assert addresses == [uf2.FLASH_START, uf2.FLASH_START + 0x1000]


def test_an_image_that_does_not_start_at_the_flash_base_has_no_boot2_stage():
    with pytest.raises(ValueError, match="boot2"):
        uf2.elf_to_uf2(make_elf([(uf2.FLASH_START + 0x100, b"x" * 16)]))


def test_a_segment_outside_the_flash_is_refused():
    with pytest.raises(ValueError, match="outside"):
        uf2.elf_to_uf2(make_elf([(0x20000000, b"x" * 16)]))
    with pytest.raises(ValueError, match="outside"):
        uf2.elf_to_uf2(make_elf([(uf2.FLASH_END - 8, b"x" * 16)]))


def test_a_file_that_is_not_a_32_bit_arm_elf_is_refused():
    with pytest.raises(ValueError, match="32-bit"):
        uf2.elf_to_uf2(make_elf([(uf2.FLASH_START, b"x")], elf_class=2))
    with pytest.raises(ValueError, match="ARM"):
        uf2.elf_to_uf2(make_elf([(uf2.FLASH_START, b"x")], machine=62))
    with pytest.raises(ValueError, match="32-bit"):
        uf2.elf_to_uf2(b"hello")


def test_an_elf_without_a_loadable_segment_is_refused():
    with pytest.raises(ValueError, match="no loadable"):
        uf2.elf_to_uf2(make_elf([]))
