"""Windows .cur (multi-resolution DIB) and .ani (RIFF ACON) binary encoders."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Iterable, Sequence

from PIL import Image


def _image_to_cur_dib(image: Image.Image) -> bytes:
    """Encode an RGBA Pillow image into a 32-bit BGRA Windows cursor DIB (XOR + AND masks)."""
    rgba = image.convert("RGBA")
    w, h = rgba.size

    # Bottom-up rows for Windows DIB
    pixels = rgba.tobytes("raw", "BGRA")
    row_stride = w * 4

    # Zero out RGB where alpha == 0 for clean rendering on legacy surfaces
    cleaned_xor = bytearray()
    raw_alpha = rgba.getchannel("A").tobytes()
    and_stride = ((w + 31) // 32) * 4
    and_rows = bytearray()

    for y in range(h - 1, -1, -1):
        row_start = y * row_stride
        row_buf = bytearray(pixels[row_start : row_start + row_stride])
        a_offset = y * w

        and_row = bytearray(and_stride)
        for x in range(w):
            a = raw_alpha[a_offset + x]
            if a == 0:
                px_off = x * 4
                row_buf[px_off] = 0
                row_buf[px_off + 1] = 0
                row_buf[px_off + 2] = 0
                and_row[x >> 3] |= 0x80 >> (x & 7)
        cleaned_xor.extend(row_buf)
        and_rows.extend(and_row)

    image_bytes = bytes(cleaned_xor) + bytes(and_rows)
    header = struct.pack(
        "<IiiHHIIiiII",
        40,              # biSize
        w,               # biWidth
        h * 2,           # biHeight (XOR + AND)
        1,               # biPlanes
        32,              # biBitCount
        0,               # biCompression = BI_RGB
        len(image_bytes),# biSizeImage
        0,               # biXPelsPerMeter
        0,               # biYPelsPerMeter
        0,               # biClrUsed
        0,               # biClrImportant
    )
    return header + image_bytes


def encode_cur(entries: Sequence[tuple[Image.Image, tuple[int, int]]]) -> bytes:
    """
    Encode one or more (Image, (hotspot_x, hotspot_y)) pairs into a Windows .cur file.

    Entries are stored largest-first (matching Windows 11 native cursors).
    """
    if not entries:
        raise ValueError("encode_cur requires at least one image entry")

    sorted_entries = sorted(entries, key=lambda item: item[0].size[0], reverse=True)
    count = len(sorted_entries)
    dir_offset = 6 + count * 16

    dibs: list[bytes] = []
    dir_records = bytearray()
    current_offset = dir_offset

    for img, (hx, hy) in sorted_entries:
        w, h = img.size
        if w > 256 or h > 256 or w <= 0 or h <= 0:
            raise ValueError(f"Cursor frame size must be between 1 and 256, got {w}x{h}")

        clamped_hx = max(0, min(w - 1, int(hx)))
        clamped_hy = max(0, min(h - 1, int(hy)))
        dib = _image_to_cur_dib(img)
        dibs.append(dib)

        w_byte = 0 if w == 256 else w
        h_byte = 0 if h == 256 else h
        dir_records.extend(
            struct.pack(
                "<BBBBHHII",
                w_byte,
                h_byte,
                0,              # bColorCount
                0,              # bReserved
                clamped_hx,     # wXHotspot
                clamped_hy,     # wYHotspot
                len(dib),       # dwBytesInRes
                current_offset, # dwImageOffset
            )
        )
        current_offset += len(dib)

    header = struct.pack("<HHH", 0, 2, count)  # idReserved=0, idType=2 (.CUR)
    return header + bytes(dir_records) + b"".join(dibs)


def _riff_chunk(chunk_id: bytes, payload: bytes) -> bytes:
    pad = b"\x00" if (len(payload) & 1) else b""
    return chunk_id + struct.pack("<I", len(payload)) + payload + pad


def encode_ani(
    frames: Sequence[Sequence[tuple[Image.Image, tuple[int, int]]]],
    jiffies_per_frame: int = 3,
    frame_rates: Sequence[int] | None = None,
    title: str = "",
    author: str = "OS Cursor Studio",
) -> bytes:
    """
    Encode animated cursor frames into a Windows .ani (RIFF ACON) file.

    Each frame is a list of (Image, (hotspot_x, hotspot_y)) multi-resolution entries.
    1 jiffy = 1/60 second (3 jiffies = 50ms = 20 FPS).
    """
    if not frames:
        raise ValueError("encode_ani requires at least one frame")

    num_frames = len(frames)
    if frame_rates is not None and len(frame_rates) != num_frames:
        raise ValueError("frame_rates length must match number of frames")

    icon_chunks = bytearray()
    for frame_entries in frames:
        cur_bytes = encode_cur(frame_entries)
        icon_chunks.extend(_riff_chunk(b"icon", cur_bytes))

    # anih chunk: 9 uint32 values (36 bytes)
    # fl = 1 (AF_ICON: frames are embedded CUR/ICO icons)
    anih_payload = struct.pack(
        "<9I",
        36,                 # cbSizeof
        num_frames,         # cFrames
        num_frames,         # cSteps
        0,                  # cx (0 when AF_ICON uses embedded sizes)
        0,                  # cy
        32,                 # cBitCount
        1,                  # cPlanes
        max(1, int(jiffies_per_frame)),
        1,                  # fl = AF_ICON
    )

    chunks = bytearray()
    chunks.extend(_riff_chunk(b"anih", anih_payload))

    if frame_rates is not None:
        rate_payload = struct.pack(f"<{num_frames}I", *[max(1, int(r)) for r in frame_rates])
        chunks.extend(_riff_chunk(b"rate", rate_payload))

    fram_inner = b"fram" + bytes(icon_chunks)
    chunks.extend(_riff_chunk(b"LIST", fram_inner))

    if title or author:
        info_inner = bytearray(b"INFO")
        if title:
            info_inner.extend(_riff_chunk(b"INAM", title.encode("utf-8", errors="replace") + b"\x00"))
        if author:
            info_inner.extend(_riff_chunk(b"IART", author.encode("utf-8", errors="replace") + b"\x00"))
        chunks.extend(_riff_chunk(b"LIST", bytes(info_inner)))

    acon_payload = b"ACON" + bytes(chunks)
    return b"RIFF" + struct.pack("<I", len(acon_payload)) + acon_payload


def write_cur_file(path: Path, entries: Sequence[tuple[Image.Image, tuple[int, int]]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode_cur(entries))
    return path


def write_ani_file(
    path: Path,
    frames: Sequence[Sequence[tuple[Image.Image, tuple[int, int]]]],
    jiffies_per_frame: int = 3,
    frame_rates: Sequence[int] | None = None,
    title: str = "",
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        encode_ani(
            frames=frames,
            jiffies_per_frame=jiffies_per_frame,
            frame_rates=frame_rates,
            title=title,
        )
    )
    return path


def build_multires_entries(
    base_render_fn,
    sizes: Iterable[int] = (128, 96, 64, 48, 32),
    supersample: int = 4,
    pixel_art: bool = False,
    native_pixel_size: int = 32,
) -> list[tuple[Image.Image, tuple[int, int]]]:
    """
    Build multi-resolution cursor entries from a drawing callback.

    base_render_fn(canvas_size: int) -> tuple[Image.Image, tuple[float, float]]
        Returns an RGBA image of size (canvas_size, canvas_size) and normalized
        hotspot (hx_norm, hy_norm) in [0.0, 1.0).
    """
    entries: list[tuple[Image.Image, tuple[int, int]]] = []
    if pixel_art:
        native_img, (hx_norm, hy_norm) = base_render_fn(native_pixel_size)
        for target_size in sizes:
            if target_size == native_pixel_size:
                resized = native_img
            else:
                resized = native_img.resize((target_size, target_size), Image.Resampling.NEAREST)
            hx = round(hx_norm * target_size)
            hy = round(hy_norm * target_size)
            entries.append((resized, (hx, hy)))
    else:
        max_size = max(sizes)
        hi_size = max_size * supersample
        hi_img, (hx_norm, hy_norm) = base_render_fn(hi_size)
        for target_size in sizes:
            resized = hi_img.resize((target_size, target_size), Image.Resampling.LANCZOS)
            hx = round(hx_norm * target_size)
            hy = round(hy_norm * target_size)
            entries.append((resized, (hx, hy)))
    return entries
