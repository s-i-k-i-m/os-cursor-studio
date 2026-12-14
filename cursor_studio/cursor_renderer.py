"""High-craft vector and pixel-art renderer for all 12 OS cursor packs."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .cur_ani_encoder import build_multires_entries, write_ani_file, write_cur_file
from .os_packs import CURSOR_ROLES, OSPackSpec, PACK_BY_ID

RGBA = Tuple[int, int, int, int]
Point = Tuple[float, float]


# ---------------------------------------------------------------------------
# Vector drawing primitives (normalized coordinates [0..1] on S x S canvas)
# ---------------------------------------------------------------------------

def _scale_pts(pts: Sequence[Point], size: int) -> List[Point]:
    return [(x * size, y * size) for x, y in pts]


def _draw_thick_closed_poly(
    draw: ImageDraw.ImageDraw,
    pts: Sequence[Point],
    fill: RGBA,
    outline: RGBA,
    outline_width: float,
) -> None:
    if outline_width > 0.5 and outline[3] > 0:
        closed = list(pts) + [pts[0]]
        w = max(1, int(round(outline_width)))
        draw.line(closed, fill=outline, width=w, joint="curve")
        r = outline_width / 2.0
        for px, py in pts:
            draw.ellipse((px - r, py - r, px + r, py + r), fill=outline)
    draw.polygon(list(pts), fill=fill)


def _apply_drop_shadow(img: Image.Image, pack: OSPackSpec) -> Image.Image:
    if pack.shadow_alpha <= 0 or pack.pixel_art:
        return img
    s = img.size[0]
    alpha = img.getchannel("A")
    shadow_alpha = alpha.point(lambda a: int(a * (pack.shadow_alpha / 255.0)))
    shadow_layer = Image.new("RGBA", (s, s), (8, 12, 22, 0))
    shadow_layer.putalpha(shadow_alpha)

    blur_r = max(1.0, s * pack.shadow_blur)
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(blur_r))

    dx = int(round(s * pack.shadow_offset[0]))
    dy = int(round(s * pack.shadow_offset[1]))
    shifted = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    shifted.alpha_composite(shadow_layer, dest=(dx, dy))
    shifted.alpha_composite(img)
    return shifted


def _arrow_polygon(variant: str) -> Tuple[List[Point], Point]:
    """Return normalized polygon points and tip hotspot for the given arrow style."""
    if variant == "mac_arrow":
        pts = [
            (0.14, 0.08),
            (0.14, 0.72),
            (0.30, 0.56),
            (0.41, 0.82),
            (0.51, 0.78),
            (0.40, 0.52),
            (0.61, 0.52),
        ]
        return pts, (0.14, 0.08)
    if variant == "fluent_arrow":
        pts = [
            (0.15, 0.08),
            (0.15, 0.74),
            (0.31, 0.58),
            (0.43, 0.83),
            (0.53, 0.78),
            (0.41, 0.54),
            (0.62, 0.52),
        ]
        return pts, (0.15, 0.08)
    if variant == "chromeos_arrow":
        pts = [
            (0.16, 0.09),
            (0.16, 0.71),
            (0.31, 0.56),
            (0.43, 0.80),
            (0.52, 0.75),
            (0.40, 0.52),
            (0.60, 0.50),
        ]
        return pts, (0.16, 0.09)
    if variant == "yaru_arrow":
        pts = [
            (0.15, 0.08),
            (0.15, 0.73),
            (0.29, 0.59),
            (0.41, 0.82),
            (0.50, 0.77),
            (0.38, 0.54),
            (0.59, 0.53),
        ]
        return pts, (0.15, 0.08)
    if variant == "breeze_arrow":
        pts = [
            (0.14, 0.08),
            (0.14, 0.75),
            (0.29, 0.57),
            (0.42, 0.83),
            (0.50, 0.79),
            (0.38, 0.53),
            (0.60, 0.49),
        ]
        return pts, (0.14, 0.08)
    if variant == "adwaita_arrow":
        pts = [
            (0.16, 0.09),
            (0.16, 0.72),
            (0.32, 0.58),
            (0.44, 0.81),
            (0.53, 0.77),
            (0.41, 0.54),
            (0.61, 0.52),
        ]
        return pts, (0.16, 0.09)
    if variant == "haiku_arrow":
        pts = [
            (0.14, 0.08),
            (0.14, 0.73),
            (0.32, 0.57),
            (0.45, 0.83),
            (0.57, 0.77),
            (0.43, 0.51),
            (0.64, 0.48),
        ]
        return pts, (0.14, 0.08)
    # aero_arrow / xp_arrow (classic Windows sleek tall pointer)
    pts = [
        (0.16, 0.08),
        (0.16, 0.76),
        (0.30, 0.62),
        (0.41, 0.85),
        (0.50, 0.81),
        (0.39, 0.58),
        (0.60, 0.58),
    ]
    return pts, (0.16, 0.08)


def _render_vector_arrow(pack: OSPackSpec, size: int, scale: float = 1.0, offset: Point = (0.0, 0.0)) -> Tuple[Image.Image, Point]:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    raw_pts, (hx, hy) = _arrow_polygon(pack.arrow_variant)
    ox, oy = offset
    pts = [((px - hx) * scale + hx + ox, (py - hy) * scale + hy + oy) for px, py in raw_pts]
    scaled = _scale_pts(pts, size)

    border_ratio = 0.075 if pack.arrow_variant in ("haiku_arrow", "chromeos_arrow") else 0.062
    _draw_thick_closed_poly(draw, scaled, pack.fill_color, pack.outline_color, size * border_ratio * scale)

    # Subtle bevel highlight for Haiku & Fluent
    if pack.arrow_variant == "haiku_arrow":
        inner = _scale_pts([
            (pts[0][0] + 0.03 * scale, pts[0][1] + 0.06 * scale),
            (pts[1][0] + 0.03 * scale, pts[1][1] - 0.08 * scale),
            (pts[2][0] + 0.02 * scale, pts[2][1] - 0.04 * scale),
        ], size)
        draw.line(inner, fill=(255, 250, 220, 190), width=max(1, int(size * 0.022 * scale)))
    elif pack.arrow_variant == "fluent_arrow":
        inner = _scale_pts([
            (pts[0][0] + 0.032 * scale, pts[0][1] + 0.06 * scale),
            (pts[6][0] - 0.05 * scale, pts[6][1] - 0.02 * scale),
        ], size)
        draw.line(inner, fill=(130, 215, 255, 165), width=max(1, int(size * 0.020 * scale)))
    elif pack.arrow_variant == "aero_arrow":
        # Subtle cool Aero gloss along left edge
        inner = _scale_pts([
            (pts[0][0] + 0.03 * scale, pts[0][1] + 0.07 * scale),
            (pts[1][0] + 0.03 * scale, pts[1][1] - 0.07 * scale),
        ], size)
        draw.line(inner, fill=(210, 236, 255, 220), width=max(1, int(size * 0.028 * scale)))

    return img, (hx + ox, hy + oy)


def _render_vector_hand(pack: OSPackSpec, size: int) -> Tuple[Image.Image, Point]:
    """Draw pointing hand cursor tailored to macOS glove, dark Linux/Fluent, light Windows, or Haiku."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if pack.hand_variant in ("mac_glove", "light_hand"):
        body_col = (255, 255, 255, 255)
        line_col = (20, 22, 26, 255)
    elif pack.hand_variant == "haiku_hand":
        body_col = (255, 234, 125, 255)
        line_col = (20, 20, 22, 255)
    else:  # dark_hand
        body_col = pack.fill_color
        line_col = pack.outline_color

    # Hand silhouette polygon (gloved pointing hand)
    outline_pts = _scale_pts([
        (0.36, 0.11),  # index tip left
        (0.43, 0.11),  # index tip right
        (0.45, 0.37),
        (0.52, 0.35),  # middle finger
        (0.57, 0.37),
        (0.59, 0.42),  # ring finger
        (0.66, 0.40),
        (0.69, 0.45),  # pinky
        (0.75, 0.46),
        (0.76, 0.65),  # outer palm
        (0.68, 0.80),  # wrist right
        (0.66, 0.88),
        (0.36, 0.88),  # wrist left
        (0.34, 0.78),
        (0.20, 0.61),  # thumb tip
        (0.19, 0.51),
        (0.26, 0.50),
        (0.34, 0.56),
        (0.34, 0.14),
    ], size)

    _draw_thick_closed_poly(draw, outline_pts, body_col, line_col, size * 0.055)

    # Rounded index fingertip & knuckle creases
    tip_r = size * 0.042
    tx, ty = 0.395 * size, 0.135 * size
    draw.ellipse((tx - tip_r, ty - tip_r, tx + tip_r, ty + tip_r), fill=body_col)

    crease_w = max(1, int(size * 0.024))
    crease_col = line_col if pack.hand_variant != "dark_hand" else (210, 225, 245, 190)
    for x_pos, y1, y2 in [(0.455, 0.41, 0.55), (0.555, 0.43, 0.56), (0.65, 0.47, 0.58)]:
        draw.line(
            [(x_pos * size, y1 * size), (x_pos * size, y2 * size)],
            fill=crease_col,
            width=crease_w,
        )
    # Wrist cuff line
    draw.line(
        [(0.37 * size, 0.82 * size), (0.65 * size, 0.82 * size)],
        fill=crease_col,
        width=crease_w,
    )

    return _apply_drop_shadow(img, pack), (0.395, 0.11)


def _render_vector_ibeam(pack: OSPackSpec, size: int) -> Tuple[Image.Image, Point]:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # For dark cursors, dark core with white halo; for light cursors, white core with dark halo
    is_light = sum(pack.fill_color[:3]) > 420
    core = pack.outline_color if is_light else pack.fill_color
    halo = pack.fill_color if is_light else pack.outline_color
    if pack.arrow_variant == "haiku_arrow":
        core = (20, 20, 22, 255)
        halo = (255, 234, 125, 255)

    cx = 0.50 * size
    y_top, y_bot = 0.16 * size, 0.84 * size
    serif = 0.13 * size

    for col, w_mult in [(halo, 0.09), (core, 0.042)]:
        w = max(1, int(round(size * w_mult)))
        draw.line([(cx, y_top), (cx, y_bot)], fill=col, width=w)
        # Top and bottom serifs
        draw.line([(cx - serif, y_top), (cx + serif, y_top)], fill=col, width=w)
        draw.line([(cx - serif, y_bot), (cx + serif, y_bot)], fill=col, width=w)
        # Subtle center crossbar
        draw.line([(cx - serif * 0.45, 0.50 * size), (cx + serif * 0.45, 0.50 * size)], fill=col, width=max(1, w - 1))

    return _apply_drop_shadow(img, pack), (0.50, 0.50)


def _render_vector_crosshair(pack: OSPackSpec, size: int) -> Tuple[Image.Image, Point]:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = cy = 0.50 * size
    arm_out = 0.36 * size
    arm_in = 0.08 * size

    is_light = sum(pack.fill_color[:3]) > 420
    core = pack.outline_color if is_light else pack.fill_color
    halo = pack.fill_color if is_light else pack.outline_color
    if pack.arrow_variant == "haiku_arrow":
        core = (20, 20, 22, 255)
        halo = (255, 234, 125, 255)

    segs = [
        ((cx - arm_out, cy), (cx - arm_in, cy)),
        ((cx + arm_in, cy), (cx + arm_out, cy)),
        ((cx, cy - arm_out), (cx, cy - arm_in)),
        ((cx, cy + arm_in), (cx, cy + arm_out)),
    ]
    for col, w_mult in [(halo, 0.095), (core, 0.046)]:
        w = max(1, int(round(size * w_mult)))
        for p1, p2 in segs:
            draw.line([p1, p2], fill=col, width=w)

    # Center targeting dot
    r = max(1.5, size * 0.025)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=pack.detail_color)
    return _apply_drop_shadow(img, pack), (0.50, 0.50)


def _render_vector_no(pack: OSPackSpec, size: int) -> Tuple[Image.Image, Point]:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = cy = 0.50 * size
    r_out = 0.32 * size

    ring_col = (220, 46, 56, 255) if pack.category != "retro" or pack.pack_id == "winxp" else pack.outline_color
    if pack.pack_id == "win7_aero":
        ring_col = (214, 48, 49, 255)

    # Outer white halo
    halo_w = max(2, int(size * 0.135))
    draw.ellipse((cx - r_out, cy - r_out, cx + r_out, cy + r_out), outline=(255, 255, 255, 255), width=halo_w)
    d = r_out * 0.68
    draw.line([(cx - d, cy - d), (cx + d, cy + d)], fill=(255, 255, 255, 255), width=halo_w)

    # Crisp colored circle + slash
    ring_w = max(2, int(size * 0.08))
    draw.ellipse((cx - r_out, cy - r_out, cx + r_out, cy + r_out), outline=ring_col, width=ring_w)
    draw.line([(cx - d, cy - d), (cx + d, cy + d)], fill=ring_col, width=ring_w)

    return _apply_drop_shadow(img, pack), (0.50, 0.50)


def _render_vector_resize(pack: OSPackSpec, size: int, angle_deg: float) -> Tuple[Image.Image, Point]:
    """Double-headed resize arrow rotated at angle_deg (0=horizontal, 90=vertical, 45=NWSE, -45=NESW)."""
    base = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(base)

    # Horizontal double arrow centered at (0.5, 0.5)
    pts = _scale_pts([
        (0.11, 0.50),  # left tip
        (0.28, 0.34),
        (0.28, 0.44),
        (0.72, 0.44),
        (0.72, 0.34),
        (0.89, 0.50),  # right tip
        (0.72, 0.66),
        (0.72, 0.56),
        (0.28, 0.56),
        (0.28, 0.66),
    ], size)
    _draw_thick_closed_poly(draw, pts, pack.fill_color, pack.outline_color, size * 0.052)

    rotated = base.rotate(-angle_deg, resample=Image.Resampling.BICUBIC)
    return _apply_drop_shadow(rotated, pack), (0.50, 0.50)


def _render_vector_size_all(pack: OSPackSpec, size: int) -> Tuple[Image.Image, Point]:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 4-way move cross polygon
    pts = _scale_pts([
        (0.50, 0.10), (0.62, 0.24), (0.55, 0.24), (0.55, 0.45),
        (0.76, 0.45), (0.76, 0.38), (0.90, 0.50), (0.76, 0.62),
        (0.76, 0.55), (0.55, 0.55), (0.55, 0.76), (0.62, 0.76),
        (0.50, 0.90), (0.38, 0.76), (0.45, 0.76), (0.45, 0.55),
        (0.24, 0.55), (0.24, 0.62), (0.10, 0.50), (0.24, 0.38),
        (0.24, 0.45), (0.45, 0.45), (0.45, 0.24), (0.38, 0.24),
    ], size)
    _draw_thick_closed_poly(draw, pts, pack.fill_color, pack.outline_color, size * 0.048)
    return _apply_drop_shadow(img, pack), (0.50, 0.50)


def _render_vector_uparrow(pack: OSPackSpec, size: int) -> Tuple[Image.Image, Point]:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pts = _scale_pts([
        (0.50, 0.10),
        (0.74, 0.40),
        (0.58, 0.40),
        (0.58, 0.86),
        (0.42, 0.86),
        (0.42, 0.40),
        (0.26, 0.40),
    ], size)
    _draw_thick_closed_poly(draw, pts, pack.fill_color, pack.outline_color, size * 0.055)
    return _apply_drop_shadow(img, pack), (0.50, 0.10)


def _render_vector_nwpen(pack: OSPackSpec, size: int) -> Tuple[Image.Image, Point]:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Tilted stylus/pen pointing to top-left (0.16, 0.16)
    pts = _scale_pts([
        (0.16, 0.16),  # nib tip
        (0.37, 0.25),
        (0.84, 0.72),
        (0.72, 0.84),
        (0.25, 0.37),
    ], size)
    _draw_thick_closed_poly(draw, pts, pack.fill_color, pack.outline_color, size * 0.055)
    # Colored accent collar near nib
    collar = _scale_pts([(0.29, 0.37), (0.37, 0.29), (0.45, 0.37), (0.37, 0.45)], size)
    draw.polygon(collar, fill=pack.detail_color)
    return _apply_drop_shadow(img, pack), (0.16, 0.16)


def _render_vector_help(pack: OSPackSpec, size: int) -> Tuple[Image.Image, Point]:
    img, hotspot = _render_vector_arrow(pack, size, scale=0.88)
    draw = ImageDraw.Draw(img)

    # Question mark badge at bottom-right
    bx, by = 0.72 * size, 0.68 * size
    r = 0.18 * size
    badge_bg = pack.detail_color
    draw.ellipse((bx - r - size * 0.03, by - r - size * 0.03, bx + r + size * 0.03, by + r + size * 0.03), fill=(255, 255, 255, 255))
    draw.ellipse((bx - r, by - r, bx + r, by + r), fill=badge_bg)

    # Crisp geometric "?" inside badge
    q_w = max(2, int(size * 0.042))
    q_col = (255, 255, 255, 255)
    ar = r * 0.48
    draw.arc((bx - ar, by - r * 0.56, bx + ar, by + r * 0.12), start=190, end=45, fill=q_col, width=q_w)
    draw.line([(bx + ar * 0.52, by - r * 0.12), (bx, by + r * 0.16)], fill=q_col, width=q_w)
    dot_r = max(1.5, size * 0.025)
    draw.ellipse((bx - dot_r, by + r * 0.42 - dot_r, bx + dot_r, by + r * 0.42 + dot_r), fill=q_col)

    return _apply_drop_shadow(img, pack), hotspot


# ---------------------------------------------------------------------------
# Animated Wait renders (Vector OSes)
# ---------------------------------------------------------------------------

def _render_beachball(size: int, frame_idx: int, total_frames: int) -> Image.Image:
    """Render macOS spinning rainbow pinwheel (SBBOD) cleanly via NumPy."""
    y_idx, x_idx = np.mgrid[0:size, 0:size]
    cx = cy = (size - 1) / 2.0
    nx = (x_idx - cx) / (size * 0.36)
    ny = (y_idx - cy) / (size * 0.36)
    r = np.sqrt(nx * nx + ny * ny)
    theta = np.arctan2(ny, nx)

    spin = (2.0 * math.pi * frame_idx) / total_frames
    # Swirl twist proportional to radius
    swirl_angle = (theta - spin + 1.15 * r) % (2.0 * math.pi)
    sector = np.floor(swirl_angle / (2.0 * math.pi / 6.0)).astype(np.int32) % 6

    palette = np.array([
        [255, 59, 48],    # Red
        [255, 149, 0],    # Orange
        [255, 204, 0],    # Yellow
        [52, 199, 89],    # Green
        [0, 122, 255],    # Blue
        [175, 82, 222],   # Purple
    ], dtype=np.float32)

    rgb = palette[sector].copy()

    # Glossy sphere shading & specular highlight
    gloss = np.clip(1.0 - 0.18 * (r ** 2), 0.72, 1.0)
    spec_dist = np.sqrt((nx + 0.28) ** 2 + (ny + 0.34) ** 2)
    specular = np.exp(-(spec_dist ** 2) / 0.16) * 0.42
    rgb = np.clip(rgb * gloss[..., None] + 255.0 * specular[..., None], 0, 255)

    # Anti-aliased outer rim
    aa = 2.0 / (size * 0.36)
    sphere_alpha = np.clip((1.0 - r) / aa, 0.0, 1.0)

    # Clean white border ring around beachball
    rim_mask = np.clip(1.0 - np.abs(r - 0.98) / (0.08 + aa), 0.0, 1.0)
    rgb = rgb * (1.0 - rim_mask[..., None]) + np.array([250, 250, 252], dtype=np.float32) * rim_mask[..., None]
    final_alpha = np.clip(np.maximum(sphere_alpha, rim_mask * (r <= 1.08)), 0.0, 1.0) * 255.0

    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[..., :3] = rgb.astype(np.uint8)
    rgba[..., 3] = final_alpha.astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def _render_spinner_wait(pack: OSPackSpec, size: int, frame_idx: int, total_frames: int) -> Image.Image:
    if pack.wait_variant == "beachball":
        img = _render_beachball(size, frame_idx, total_frames)
        return _apply_drop_shadow(img, pack)

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = cy = 0.50 * size
    angle = (360.0 * frame_idx) / total_frames

    if pack.wait_variant == "google_4color":
        r = 0.34 * size
        # Soft white pill backing ring for readability
        draw.ellipse((cx - r - size * 0.07, cy - r - size * 0.07, cx + r + size * 0.07, cy + r + size * 0.07),
                     outline=(255, 255, 255, 240), width=max(3, int(size * 0.14)))
        colors = [
            (66, 133, 244, 255),   # Google Blue
            (234, 67, 53, 255),    # Red
            (251, 188, 5, 255),    # Yellow
            (52, 168, 83, 255),    # Green
        ]
        arc_w = max(3, int(size * 0.115))
        bbox = (cx - r, cy - r, cx + r, cy + r)
        for i, col in enumerate(colors):
            start = (angle + i * 90) % 360
            draw.arc(bbox, start=start, end=start + 74, fill=col, width=arc_w)
        return _apply_drop_shadow(img, pack)

    if pack.wait_variant in ("fluent_ring", "adwaita_ring"):
        r = 0.34 * size
        bbox = (cx - r, cy - r, cx + r, cy + r)
        # Contrast halo + subtle track
        draw.ellipse(bbox, outline=(255, 255, 255, 210), width=max(3, int(size * 0.14)))
        draw.ellipse(bbox, outline=(28, 34, 46, 200), width=max(2, int(size * 0.085)))
        # Animated variable-length arc
        pulse = 0.5 + 0.5 * math.sin(2.0 * math.pi * frame_idx / total_frames)
        span = 90 + 130 * pulse
        draw.arc(bbox, start=angle, end=angle + span, fill=pack.detail_color, width=max(2, int(size * 0.095)))
        return _apply_drop_shadow(img, pack)

    if pack.wait_variant == "segmented_ring":
        # Ubuntu Yaru 12-dot orbiting fading ring
        r = 0.33 * size
        dot_r = 0.068 * size
        # Backdrop dark ring
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, 220), width=max(3, int(size * 0.14)))
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(42, 34, 42, 235), width=max(2, int(size * 0.095)))
        steps = 12
        active = int((frame_idx / total_frames) * steps)
        for i in range(steps):
            theta = (2.0 * math.pi * i) / steps - math.pi / 2
            px = cx + r * math.cos(theta)
            py = cy + r * math.sin(theta)
            dist = (i - active) % steps
            alpha = int(255 * max(0.15, 1.0 - dist / (steps * 0.75)))
            col = (233, 84, 32, alpha)
            draw.ellipse((px - dot_r, py - dot_r, px + dot_r, py + dot_r), fill=col)
        return _apply_drop_shadow(img, pack)

    if pack.wait_variant == "plasma_arc":
        r_out = 0.36 * size
        r_in = 0.22 * size
        draw.ellipse((cx - r_out, cy - r_out, cx + r_out, cy + r_out), outline=(255, 255, 255, 210), width=max(2, int(size * 0.11)))
        draw.ellipse((cx - r_out, cy - r_out, cx + r_out, cy + r_out), outline=(35, 38, 41, 230), width=max(2, int(size * 0.07)))
        draw.arc((cx - r_out, cy - r_out, cx + r_out, cy + r_out), start=angle, end=angle + 145, fill=(61, 174, 233, 255), width=max(2, int(size * 0.08)))
        draw.arc((cx - r_in, cy - r_in, cx + r_in, cy + r_in), start=-angle * 1.0, end=-angle * 1.0 + 130, fill=(252, 252, 252, 240), width=max(2, int(size * 0.06)))
        return _apply_drop_shadow(img, pack)

    if pack.wait_variant == "aero_ring":
        # Windows 7 glassy cyan ring with glowing orbit bead
        r = 0.33 * size
        bbox = (cx - r, cy - r, cx + r, cy + r)
        draw.ellipse(bbox, outline=(255, 255, 255, 235), width=max(3, int(size * 0.15)))
        draw.ellipse(bbox, outline=(25, 125, 165, 225), width=max(2, int(size * 0.10)))
        draw.arc(bbox, start=angle, end=angle + 120, fill=(102, 227, 255, 255), width=max(2, int(size * 0.09)))
        rad = math.radians(angle + 115)
        bx, by = cx + r * math.cos(rad), cy + r * math.sin(rad)
        br = 0.075 * size
        draw.ellipse((bx - br, by - br, bx + br, by + br), fill=(225, 250, 255, 255), outline=(0, 150, 199, 255), width=max(1, int(size * 0.02)))
        return _apply_drop_shadow(img, pack)

    if pack.wait_variant == "hourglass_xp":
        # Classic Windows XP blue-glass hourglass with flip in last 3 frames
        hg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hg)
        progress = min(1.0, frame_idx / max(1, total_frames - 4))
        flip_angle = 0.0
        if frame_idx >= total_frames - 3:
            flip_step = (frame_idx - (total_frames - 3) + 1) / 3.0
            flip_angle = 180.0 * flip_step

        # Glass outline + caps
        frame_col = (24, 34, 54, 255)
        glass_col = (232, 244, 255, 235)
        sand_col = (46, 134, 222, 255)

        bulb = _scale_pts([
            (0.28, 0.19), (0.72, 0.19), (0.70, 0.36), (0.54, 0.50),
            (0.70, 0.64), (0.72, 0.81), (0.28, 0.81), (0.30, 0.64),
            (0.46, 0.50), (0.30, 0.36),
        ], size)
        _draw_thick_closed_poly(hd, bulb, glass_col, frame_col, size * 0.045)

        # Top sand level shrinking, bottom sand pile growing
        if flip_angle == 0.0:
            top_h = 0.25 * (1.0 - progress)
            if top_h > 0.02:
                y0 = 0.48 - top_h
                w_ratio = top_h / 0.25
                top_sand = _scale_pts([
                    (0.50 - 0.17 * w_ratio, y0),
                    (0.50 + 0.17 * w_ratio, y0),
                    (0.52, 0.48),
                    (0.48, 0.48),
                ], size)
                hd.polygon(top_sand, fill=sand_col)
            # Falling stream
            if progress < 0.96:
                hd.line([(0.50 * size, 0.48 * size), (0.50 * size, 0.77 * size)], fill=(116, 185, 255, 255), width=max(1, int(size * 0.025)))
            bot_h = 0.22 * progress
            if bot_h > 0.01:
                bot_sand = _scale_pts([
                    (0.50, 0.78 - bot_h),
                    (0.67, 0.78),
                    (0.33, 0.78),
                ], size)
                hd.polygon(bot_sand, fill=sand_col)

        # Wooden/metallic XP caps
        cap_col = (72, 118, 175, 255)
        for y1, y2 in [(0.13, 0.21), (0.79, 0.87)]:
            hd.rounded_rectangle(
                (0.24 * size, y1 * size, 0.76 * size, y2 * size),
                radius=max(2, int(size * 0.025)),
                fill=cap_col,
                outline=frame_col,
                width=max(1, int(size * 0.032)),
            )

        if flip_angle != 0.0:
            hg = hg.rotate(-flip_angle, resample=Image.Resampling.BICUBIC)
        return _apply_drop_shadow(hg, pack)

    # haiku_gear: spinning dual interlocking gears in Haiku gold & cyan
    gear = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gear)
    teeth = 8
    r_outer, r_inner = 0.36 * size, 0.26 * size
    rot_rad = math.radians(angle)
    pts = []
    for i in range(teeth * 2):
        a1 = rot_rad + (2 * math.pi * i) / (teeth * 2)
        a2 = rot_rad + (2 * math.pi * (i + 0.55)) / (teeth * 2)
        rad = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + rad * math.cos(a1), cy + rad * math.sin(a1)))
        pts.append((cx + rad * math.cos(a2), cy + rad * math.sin(a2)))
    _draw_thick_closed_poly(gd, pts, (255, 224, 102, 255), (22, 22, 26, 255), size * 0.045)
    hub_r = 0.12 * size
    gd.ellipse((cx - hub_r, cy - hub_r, cx + hub_r, cy + hub_r), fill=(78, 168, 222, 255), outline=(22, 22, 26, 255), width=max(2, int(size * 0.04)))
    return _apply_drop_shadow(gear, pack)


# ---------------------------------------------------------------------------
# Authentic 32x32 Pixel-Art Sprites for Retro OS Packs (Win95, Mac OS 9, Amiga)
# ---------------------------------------------------------------------------

def _new_pixel_canvas() -> Image.Image:
    return Image.new("RGBA", (32, 32), (0, 0, 0, 0))


def _paint_grid(grid: Sequence[str], palette: Dict[str, RGBA], ox: int = 0, oy: int = 0) -> Image.Image:
    img = _new_pixel_canvas()
    px = img.load()
    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            col = palette.get(ch)
            if col and 0 <= ox + x < 32 and 0 <= oy + y < 32:
                px[ox + x, oy + y] = col
    return img


_WIN95_ARROW_GRID = [
    "B...............",
    "BB..............",
    "BWB.............",
    "BWWB............",
    "BWWWB...........",
    "BWWWWB..........",
    "BWWWWWB.........",
    "BWWWWWWB........",
    "BWWWWWWWB.......",
    "BWWWWWWWWB......",
    "BWWWWWWWWWB.....",
    "BWWWWWWBBBB.....",
    "BWWWBWWB........",
    "BWWB.BWWB.......",
    "BWB..BWWB.......",
    "BB....BWWB......",
    "B.....BWWB......",
    ".......BB.......",
]

_MAC_CLASSIC_ARROW_GRID = [
    "WW..............",
    "WBW.............",
    "WBBW............",
    "WBBBW...........",
    "WBBBBW..........",
    "WBBBBBW.........",
    "WBBBBBBW........",
    "WBBBBBBBW.......",
    "WBBBBBBBBW......",
    "WBBBBBBBBBW.....",
    "WBBBBBBWWWW.....",
    "WBBBWBBW........",
    "WBBWWBBW........",
    "WBW..WBBW.......",
    "WW...WBBW.......",
    "......WW........",
]

_AMIGA_ARROW_GRID = [
    "B...............",
    "BB..............",
    "BRB.............",
    "BRRB............",
    "BRRWB...........",
    "BRRWWB..........",
    "BRRRWWB.........",
    "BRRRWWWB........",
    "BRRRRWWWB.......",
    "BRRRRWWWWB......",
    "BRRRRRWWWWB.....",
    "BRRRRBBBBBB.....",
    "BRRBBRB.........",
    "BRB..BRB........",
    "BB...BRRB.......",
    "......BRB.......",
    ".......BB.......",
]

_PIXEL_HAND_GRID = [
    ".....BB.........",
    "....BWWB........",
    "....BWWB........",
    "....BWWB........",
    "....BWWB........",
    "....BWWBBB......",
    "....BWWBWWBBB...",
    "....BWWBWWBWWBB.",
    ".BBB.BWWBWWBWWWB",
    "BWWWBWWWWWWWWWWB",
    "BWWWWWWWWWWWWWWB",
    ".BWWWWWWWWWWWWWB",
    "..BWWWWWWWWWWWWB",
    "..BWWWWWWWWWWWB.",
    "...BWWWWWWWWWWB.",
    "....BWWWWWWWWB..",
    "....BWWWWWWWWB..",
    "....BBBBBBBBBB..",
]


def _render_pixel_role(pack: OSPackSpec, role: str, frame_idx: int = 0) -> Tuple[Image.Image, Point]:
    B = (0, 0, 0, 255)
    W = (255, 255, 255, 255)
    R = (255, 85, 0, 255)     # Amiga orange-red
    S = (224, 182, 58, 255)   # Retro sand gold
    G = (165, 165, 165, 255)
    pal = {"B": B, "W": W, "R": R, "S": S, "G": G}

    if pack.pack_id == "macos_classic":
        arrow_grid = _MAC_CLASSIC_ARROW_GRID
        arrow_pal = {"W": W, "B": B}
        tip = (1 / 32, 1 / 32)
        ox, oy = 1, 1
    elif pack.pack_id == "amiga_workbench":
        arrow_grid = _AMIGA_ARROW_GRID
        arrow_pal = {"B": B, "W": W, "R": R}
        tip = (1 / 32, 1 / 32)
        ox, oy = 1, 1
    else:
        arrow_grid = _WIN95_ARROW_GRID
        arrow_pal = {"B": B, "W": W}
        tip = (2 / 32, 2 / 32)
        ox, oy = 2, 2

    if role == "Arrow":
        return _paint_grid(arrow_grid, arrow_pal, ox, oy), tip

    if role == "Hand":
        hpal = {"B": B, "W": W if pack.pack_id != "amiga_workbench" else (255, 215, 175, 255)}
        return _paint_grid(_PIXEL_HAND_GRID, hpal, 5, 4), (10 / 32, 4 / 32)

    if role == "IBeam":
        img = _new_pixel_canvas()
        d = ImageDraw.Draw(img)
        if pack.pack_id == "macos_classic":
            for col, w in [(W, 3), (B, 1)]:
                d.line([(16, 5), (16, 26)], fill=col, width=w)
                d.line([(12, 5), (20, 5)], fill=col, width=w)
                d.line([(12, 26), (20, 26)], fill=col, width=w)
                d.line([(14, 16), (18, 16)], fill=col, width=w)
        else:
            for col, w in [(W, 3), (B, 1)]:
                d.line([(16, 5), (16, 26)], fill=col, width=w)
                d.line([(11, 5), (21, 5)], fill=col, width=w)
                d.line([(11, 26), (21, 26)], fill=col, width=w)
        return img, (0.5, 0.5)

    if role == "Crosshair":
        img = _new_pixel_canvas()
        d = ImageDraw.Draw(img)
        for col, w in [(W, 3), (B, 1)]:
            d.line([(5, 16), (13, 16)], fill=col, width=w)
            d.line([(19, 16), (27, 16)], fill=col, width=w)
            d.line([(16, 5), (16, 13)], fill=col, width=w)
            d.line([(16, 19), (16, 27)], fill=col, width=w)
        d.point((16, 16), fill=R if pack.pack_id == "amiga_workbench" else B)
        return img, (0.5, 0.5)

    if role == "No":
        img = _new_pixel_canvas()
        d = ImageDraw.Draw(img)
        d.ellipse((6, 6, 25, 25), outline=W, width=4)
        d.line([(9, 9), (22, 22)], fill=W, width=4)
        col = R if pack.pack_id == "amiga_workbench" else B
        d.ellipse((7, 7, 24, 24), outline=col, width=2)
        d.line([(9, 9), (22, 22)], fill=col, width=2)
        return img, (0.5, 0.5)

    if role in ("SizeNS", "SizeWE", "SizeNWSE", "SizeNESW", "SizeAll", "UpArrow", "NWPen"):
        # Clean crisp pixel-aliased geometric icons on 32x32
        img = _new_pixel_canvas()
        d = ImageDraw.Draw(img)
        fill_c = R if pack.pack_id == "amiga_workbench" else (B if pack.pack_id == "macos_classic" else W)
        out_c = W if pack.pack_id == "macos_classic" else B
        if role == "SizeNS":
            for c, w in [(out_c, 3), (fill_c, 1)]:
                d.line([(16, 4), (16, 27)], fill=c, width=w)
            d.polygon([(16, 3), (11, 9), (21, 9)], fill=fill_c, outline=out_c)
            d.polygon([(16, 28), (11, 22), (21, 22)], fill=fill_c, outline=out_c)
            return img, (0.5, 0.5)
        if role == "SizeWE":
            for c, w in [(out_c, 3), (fill_c, 1)]:
                d.line([(4, 16), (27, 16)], fill=c, width=w)
            d.polygon([(3, 16), (9, 11), (9, 21)], fill=fill_c, outline=out_c)
            d.polygon([(28, 16), (22, 11), (22, 21)], fill=fill_c, outline=out_c)
            return img, (0.5, 0.5)
        if role == "SizeNWSE":
            for c, w in [(out_c, 3), (fill_c, 1)]:
                d.line([(6, 6), (25, 25)], fill=c, width=w)
            d.polygon([(5, 5), (12, 5), (5, 12)], fill=fill_c, outline=out_c)
            d.polygon([(26, 26), (19, 26), (26, 19)], fill=fill_c, outline=out_c)
            return img, (0.5, 0.5)
        if role == "SizeNESW":
            for c, w in [(out_c, 3), (fill_c, 1)]:
                d.line([(25, 6), (6, 25)], fill=c, width=w)
            d.polygon([(26, 5), (19, 5), (26, 12)], fill=fill_c, outline=out_c)
            d.polygon([(5, 26), (12, 26), (5, 19)], fill=fill_c, outline=out_c)
            return img, (0.5, 0.5)
        if role == "SizeAll":
            for c, w in [(out_c, 3), (fill_c, 1)]:
                d.line([(16, 4), (16, 27)], fill=c, width=w)
                d.line([(4, 16), (27, 16)], fill=c, width=w)
            d.polygon([(16, 3), (12, 8), (20, 8)], fill=fill_c, outline=out_c)
            d.polygon([(16, 28), (12, 23), (20, 23)], fill=fill_c, outline=out_c)
            d.polygon([(3, 16), (8, 12), (8, 20)], fill=fill_c, outline=out_c)
            d.polygon([(28, 16), (23, 12), (23, 20)], fill=fill_c, outline=out_c)
            return img, (0.5, 0.5)
        if role == "UpArrow":
            d.polygon([(16, 3), (9, 12), (13, 12), (13, 28), (19, 28), (19, 12), (23, 12)], fill=fill_c, outline=out_c)
            return img, (0.5, 3 / 32)
        # NWPen
        d.polygon([(5, 5), (11, 7), (26, 22), (22, 26), (7, 11)], fill=fill_c, outline=out_c)
        return img, (5 / 32, 5 / 32)

    if role == "Help":
        img, tip = _render_pixel_role(pack, "Arrow")
        d = ImageDraw.Draw(img)
        d.rectangle((18, 14, 27, 27), fill=W, outline=B)
        # Pixel "?"
        q_pts = [(21, 17), (22, 16), (23, 16), (24, 17), (24, 19), (23, 20), (22, 21), (22, 22), (22, 24)]
        for qx, qy in q_pts:
            img.putpixel((qx, qy), R if pack.pack_id == "amiga_workbench" else B)
        return img, tip

    if role == "Wait":
        return _render_pixel_wait(pack, frame_idx), (0.5, 0.5)

    # AppStarting: crisp pixel arrow + dedicated mini pixel badge
    img, tip = _render_pixel_role(pack, "Arrow")
    d = ImageDraw.Draw(img)
    if pack.wait_variant == "wristwatch":
        d.rectangle((20, 14, 24, 29), fill=B, outline=W)
        d.ellipse((16, 16, 28, 28), fill=W, outline=B, width=1)
        ang = (2.0 * math.pi * frame_idx) / pack.wait_frames - math.pi / 2
        d.line([(22, 22), (int(round(22 + 3.5 * math.cos(ang))), int(round(22 + 3.5 * math.sin(ang))))], fill=B, width=1)
    elif pack.wait_variant == "amiga_zzz":
        for cx, cy, r in [(19, 25, 3), (23, 24, 4), (27, 25, 3)]:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=W, outline=B)
        for cx, cy, r in [(19, 25, 2), (23, 24, 3), (27, 25, 2)]:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=W)
        zy = 16 - (frame_idx % 2)
        d.line([(20, zy), (25, zy), (20, zy + 4), (25, zy + 4)], fill=R, width=1)
    else:
        # Crisp mini Win95 pixel hourglass at (17..27, 15..29)
        d.rectangle((17, 15, 27, 16), fill=B)
        d.rectangle((17, 28, 27, 29), fill=B)
        d.polygon([(18, 17), (26, 17), (23, 22), (26, 27), (18, 27), (21, 22)], fill=W, outline=B)
        if frame_idx % 2 == 0:
            d.line([(20, 19), (24, 19)], fill=S)
            d.line([(21, 25), (23, 25)], fill=S)
        else:
            d.line([(21, 20), (23, 20)], fill=S)
            d.line([(19, 26), (25, 26)], fill=S)
        d.point((22, 23 + (frame_idx % 2)), fill=S)
    return img, tip


def _render_pixel_wait(pack: OSPackSpec, frame_idx: int) -> Image.Image:
    B = (0, 0, 0, 255)
    W = (255, 255, 255, 255)
    R = (255, 85, 0, 255)
    S = (224, 182, 58, 255)
    img = _new_pixel_canvas()
    d = ImageDraw.Draw(img)

    if pack.wait_variant == "wristwatch":
        # Classic Mac OS 9 ticking wristwatch
        d.rectangle((12, 3, 19, 8), fill=B, outline=W)
        d.rectangle((12, 23, 19, 28), fill=B, outline=W)
        d.ellipse((7, 7, 24, 24), fill=W, outline=B, width=2)
        # Crown
        d.rectangle((24, 14, 26, 17), fill=B)
        # Tick marks
        for tx, ty in [(16, 9), (16, 22), (9, 16), (22, 16)]:
            img.putpixel((tx, ty), B)
        ang = (2.0 * math.pi * frame_idx) / pack.wait_frames - math.pi / 2
        hx = int(round(16 + 5 * math.cos(ang)))
        hy = int(round(16 + 5 * math.sin(ang)))
        d.line([(16, 16), (hx, hy)], fill=B, width=1)
        d.line([(16, 16), (19, 14)], fill=B, width=1)
        return img

    if pack.wait_variant == "amiga_zzz":
        # Classic Amiga Workbench Zzz Sleep Cloud
        # Cloud puffs
        for cx, cy, r in [(11, 20, 5), (16, 18, 6), (21, 20, 5), (16, 22, 5)]:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=W, outline=B)
        for cx, cy, r in [(11, 20, 4), (16, 18, 5), (21, 20, 4)]:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=W)
        # Small bubbles below cloud
        d.ellipse((7, 25, 10, 28), fill=W, outline=B)
        # Animated Z letters bobbing upward
        bob = frame_idx % 4
        # Big Z
        z_y = 6 - (bob % 2)
        d.line([(11, z_y), (17, z_y), (11, z_y + 5), (17, z_y + 5)], fill=R, width=1)
        # Outline Z
        z2_y = 11 - ((frame_idx // 2) % 2)
        d.line([(20, z2_y), (24, z2_y), (20, z2_y + 4), (24, z2_y + 4)], fill=B, width=1)
        # Small "z" inside cloud
        d.line([(13, 18), (18, 18), (13, 21), (18, 21)], fill=B, width=1)
        return img

    # Win95 pixel hourglass (12 frames, flips on last 2)
    if frame_idx >= pack.wait_frames - 2:
        # Horizontal tilted frame
        d.rectangle((7, 10, 24, 21), fill=W, outline=B)
        d.line([(11, 13), (20, 18)], fill=S, width=2)
        return img

    prog = frame_idx / max(1, pack.wait_frames - 3)
    d.rectangle((8, 4, 23, 6), fill=B)
    d.rectangle((8, 25, 23, 27), fill=B)
    d.polygon([(9, 7), (22, 7), (17, 15), (22, 24), (9, 24), (14, 15)], fill=W, outline=B)
    # Top sand
    top_rows = int(round(6 * (1.0 - prog)))
    for dy in range(top_rows):
        y = 14 - dy
        w = max(1, dy)
        d.line([(16 - w, y), (16 + w, y)], fill=S)
    # Falling pixels
    if prog < 0.95:
        for py in range(16, 23, 2):
            img.putpixel((16, py + (frame_idx % 2)), S)
    # Bottom sand
    bot_rows = int(round(6 * prog))
    for dy in range(bot_rows):
        y = 23 - dy
        w = max(1, 5 - dy)
        d.line([(16 - w, y), (16 + w, y)], fill=S)
    return img


# ---------------------------------------------------------------------------
# Public Rendering API
# ---------------------------------------------------------------------------

def render_static_role(pack: OSPackSpec, role: str, size: int) -> Tuple[Image.Image, Point]:
    """Render a static cursor role at `size x size` and return (Image, normalized_hotspot)."""
    if pack.pixel_art:
        return _render_pixel_role(pack, role, frame_idx=0)

    if role == "Arrow":
        img, tip = _render_vector_arrow(pack, size)
        return _apply_drop_shadow(img, pack), tip
    if role == "Hand":
        return _render_vector_hand(pack, size)
    if role == "IBeam":
        return _render_vector_ibeam(pack, size)
    if role == "Help":
        return _render_vector_help(pack, size)
    if role == "Crosshair":
        return _render_vector_crosshair(pack, size)
    if role == "No":
        return _render_vector_no(pack, size)
    if role == "SizeWE":
        return _render_vector_resize(pack, size, 0.0)
    if role == "SizeNS":
        return _render_vector_resize(pack, size, 90.0)
    if role == "SizeNWSE":
        return _render_vector_resize(pack, size, 45.0)
    if role == "SizeNESW":
        return _render_vector_resize(pack, size, -45.0)
    if role == "SizeAll":
        return _render_vector_size_all(pack, size)
    if role == "NWPen":
        return _render_vector_nwpen(pack, size)
    if role == "UpArrow":
        return _render_vector_uparrow(pack, size)
    raise ValueError(f"Unsupported static cursor role: {role}")


def render_animated_frame(pack: OSPackSpec, role: str, size: int, frame_idx: int) -> Tuple[Image.Image, Point]:
    """Render one frame of Wait or AppStarting at `size x size`."""
    if pack.pixel_art:
        return _render_pixel_role(pack, role, frame_idx=frame_idx)

    if role == "Wait":
        return _render_spinner_wait(pack, size, frame_idx, pack.wait_frames), (0.50, 0.50)

    if role == "AppStarting":
        arrow_img, tip = _render_vector_arrow(pack, size, scale=0.82)
        badge_sz = max(16, int(round(size * 0.46)))
        badge = _render_spinner_wait(pack, badge_sz, frame_idx, pack.wait_frames)
        dest_x = int(round(size * 0.48))
        dest_y = int(round(size * 0.48))
        arrow_img.alpha_composite(badge, dest=(dest_x, dest_y))
        return _apply_drop_shadow(arrow_img, pack), tip

    raise ValueError(f"Role {role} is not animated")


def render_preview_image(pack: OSPackSpec, role: str, size: int = 64, frame_idx: int = 0) -> Image.Image:
    """Render a sharp RGBA preview image for UI cards or thumbnails."""
    if role in ("Wait", "AppStarting"):
        if pack.pixel_art:
            img, _ = render_animated_frame(pack, role, 32, frame_idx)
            return img.resize((size, size), Image.Resampling.NEAREST)
        hi, _ = render_animated_frame(pack, role, size * 2, frame_idx)
        return hi.resize((size, size), Image.Resampling.LANCZOS)

    if pack.pixel_art:
        img, _ = render_static_role(pack, role, 32)
        return img.resize((size, size), Image.Resampling.NEAREST)
    hi, _ = render_static_role(pack, role, size * 2)
    return hi.resize((size, size), Image.Resampling.LANCZOS)


def generate_pack_files(
    pack: OSPackSpec,
    output_dir: Path,
    sizes: Sequence[int] = (128, 96, 64, 48, 32),
    ani_sizes: Sequence[int] = (64, 48, 32),
    force: bool = False,
) -> Dict[str, Path]:
    """Generate all 15 .cur/.ani files for `pack` inside `output_dir / pack.pack_id`."""
    pack_dir = output_dir / pack.pack_id
    pack_dir.mkdir(parents=True, exist_ok=True)
    result: Dict[str, Path] = {}

    for role_spec in CURSOR_ROLES:
        ext = ".ani" if role_spec.animated else ".cur"
        out_path = pack_dir / f"{role_spec.role}{ext}"
        result[role_spec.role] = out_path

        if out_path.exists() and not force:
            continue

        if role_spec.animated:
            frames = []
            for f_idx in range(pack.wait_frames):
                def _frame_fn(sz: int, idx: int = f_idx) -> Tuple[Image.Image, Point]:
                    return render_animated_frame(pack, role_spec.role, sz, idx)

                frames.append(
                    build_multires_entries(
                        _frame_fn,
                        sizes=ani_sizes,
                        supersample=2,
                        pixel_art=pack.pixel_art,
                    )
                )
            write_ani_file(
                out_path,
                frames=frames,
                jiffies_per_frame=pack.wait_jiffies,
                title=f"{pack.name} - {role_spec.title_en}",
            )
        else:
            def _static_fn(sz: int, r: str = role_spec.role) -> Tuple[Image.Image, Point]:
                return render_static_role(pack, r, sz)

            entries = build_multires_entries(
                _static_fn,
                sizes=sizes,
                supersample=3,
                pixel_art=pack.pixel_art,
            )
            write_cur_file(out_path, entries)

    return result


def generate_all_packs(
    output_dir: Path,
    force: bool = False,
    progress_cb: Callable[[int, int, str], None] | None = None,
) -> Dict[str, Dict[str, Path]]:
    """Generate cursor files for all 12 OS packs."""
    all_files: Dict[str, Dict[str, Path]] = {}
    total = len(PACK_BY_ID)
    for idx, pack in enumerate(PACK_BY_ID.values(), start=1):
        if progress_cb:
            progress_cb(idx, total, pack.name)
        all_files[pack.pack_id] = generate_pack_files(pack, output_dir, force=force)
    return all_files
