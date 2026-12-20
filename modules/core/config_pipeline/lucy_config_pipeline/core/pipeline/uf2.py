from __future__ import annotations

import struct

MAGIC_START0 = 0x0A324655
MAGIC_START1 = 0x9E5D5157
MAGIC_END = 0x0AB16F30
FLAG_FAMILY_ID = 0x00002000
RP2040_FAMILY_ID = 0xE48BFF56
PAYLOAD_SIZE = 256
BLOCK_SIZE = 512
FLASH_START = 0x10000000
FLASH_END = 0x10200000
PT_LOAD = 1
EM_ARM = 40


def load_segments(elf: bytes) -> list[tuple[int, bytes]]:
    if elf[:4] != b"\x7fELF" or elf[4] != 1 or elf[5] != 1:
        raise ValueError("not a 32-bit little-endian ELF file")
    machine = struct.unpack_from("<H", elf, 0x12)[0]
    if machine != EM_ARM:
        raise ValueError(f"ELF machine {machine} is not ARM")
    phoff = struct.unpack_from("<I", elf, 0x1C)[0]
    phentsize, phnum = struct.unpack_from("<HH", elf, 0x2A)
    segments = []
    for index in range(phnum):
        fields = struct.unpack_from("<IIIIIIII", elf, phoff + index * phentsize)
        kind, offset, _vaddr, paddr, filesz = fields[:5]
        if kind != PT_LOAD or filesz == 0:
            continue
        if not FLASH_START <= paddr < FLASH_END or paddr + filesz > FLASH_END:
            raise ValueError(f"segment at {paddr:#x} is outside the RP2040 flash")
        segments.append((paddr, elf[offset : offset + filesz]))
    if not segments:
        raise ValueError("the ELF has no loadable segment")
    if min(address for address, _ in segments) != FLASH_START:
        raise ValueError("the image does not start at the flash base, no boot2 stage")
    return sorted(segments)


def elf_to_uf2(elf: bytes) -> bytes:
    pages: dict[int, bytearray] = {}
    for address, data in load_segments(elf):
        for offset, byte in enumerate(data):
            target = address + offset
            page = pages.setdefault(
                target - target % PAYLOAD_SIZE, bytearray(PAYLOAD_SIZE)
            )
            page[target % PAYLOAD_SIZE] = byte
    chunks = [(address, bytes(pages[address])) for address in sorted(pages)]
    blocks = []
    for number, (address, data) in enumerate(chunks):
        header = struct.pack(
            "<IIIIIIII",
            MAGIC_START0,
            MAGIC_START1,
            FLAG_FAMILY_ID,
            address,
            len(data),
            number,
            len(chunks),
            RP2040_FAMILY_ID,
        )
        body = data.ljust(BLOCK_SIZE - len(header) - 4, b"\x00")
        blocks.append(header + body + struct.pack("<I", MAGIC_END))
    return b"".join(blocks)
