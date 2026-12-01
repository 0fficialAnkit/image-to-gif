import io
import math
import time
from pathlib import Path

import numpy as np
import scipy.ndimage
from PIL import Image, ImageColor, ImageOps


EFFECT_PARAMS = {
    "cinematic": {
        "zoom_delta": 0.12,
        "max_tilt": 0.45,
        "pan_rate": 0.45,
        "pad_ratio": 0.96,
        "static_zoom": False,
        "reverse_cycle": False,
    },
    "kenburns": {
        "zoom_delta": 0.14,
        "max_tilt": 0.35,
        "pan_rate": 0.55,
        "pad_ratio": 0.96,
        "static_zoom": False,
        "reverse_cycle": False,
    },
    "zoom_out": {
        "zoom_delta": 0.14,
        "max_tilt": 0.35,
        "pan_rate": 0.50,
        "pad_ratio": 0.96,
        "static_zoom": False,
        "reverse_cycle": True,
    },
    "breathe": {
        "zoom_delta": 0.04,
        "max_tilt": 0.25,
        "pan_rate": 0.20,
        "pad_ratio": 0.96,
        "static_zoom": False,
        "reverse_cycle": False,
    },
    "float": {
        "zoom_delta": 0.05,
        "max_tilt": 0.80,
        "pan_rate": 0.00,
        "pad_ratio": 0.94,
        "static_zoom": True,
        "reverse_cycle": False,
    },
    "sway": {
        "zoom_delta": 0.03,
        "max_tilt": 0.30,
        "pan_rate": 0.00,
        "pad_ratio": 0.96,
        "static_zoom": True,
        "reverse_cycle": False,
    },
}

EFFECT_CHOICES = tuple(EFFECT_PARAMS.keys())
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG"}

ASPECT_RATIOS = {
    "original": None,
    "1:1": (1, 1),
    "16:9": (16, 9),
    "9:16": (9, 16),
    "4:5": (4, 5),
}


def load_image_from_bytes(image_bytes, bg_color="#ffffff", max_working_dim=1600):
    """Validate JPEG/PNG bytes, apply EXIF orientation, flatten alpha, and cap working size."""
    if not image_bytes:
        raise ValueError("Uploaded file is empty.")

    with Image.open(io.BytesIO(image_bytes)) as img:
        if img.format not in ALLOWED_IMAGE_FORMATS:
            raise ValueError("Only JPEG, JPG, and PNG images are supported.")

        img = ImageOps.exif_transpose(img)

        has_alpha = img.mode in ("RGBA", "LA") or (
            img.mode == "P" and "transparency" in img.info
        )
        if has_alpha:
            rgba = img.convert("RGBA")
            rgb_bg = ImageColor.getrgb(bg_color)
            background = Image.new("RGBA", rgba.size, (*rgb_bg[:3], 255))
            img = Image.alpha_composite(background, rgba).convert("RGB")
        elif img.mode != "RGB":
            img = img.convert("RGB")
        else:
            img = img.copy()

    # Cap working resolution to keep memory and CPU bounded on free hosting tiers
    longest = max(img.size)
    if max_working_dim and longest > max_working_dim:
        scale = max_working_dim / longest
        new_size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
        img = img.resize(new_size, Image.Resampling.LANCZOS)

    return img


def resolve_output_size(orig_w, orig_h, max_size=640, aspect="original"):
    """Compute output dimensions from max_size and an optional aspect ratio preset."""
    if aspect not in ASPECT_RATIOS:
        raise ValueError(f"Unsupported aspect ratio: {aspect}")

    ratio = ASPECT_RATIOS[aspect]
    if ratio is None:
        target_aspect = orig_w / orig_h
    else:
        target_aspect = ratio[0] / ratio[1]

    longest_src = max(orig_w, orig_h)
    capped = min(max_size, longest_src) if ratio is None else max_size

    if target_aspect >= 1.0:
        out_w = max(1, int(round(capped)))
        out_h = max(1, int(round(out_w / target_aspect)))
    else:
        out_h = max(1, int(round(capped)))
        out_w = max(1, int(round(out_h * target_aspect)))

    return out_w, out_h


def compute_safe_fov(orig_w, orig_h, target_aspect, max_tilt_deg, pad_ratio=0.96):
    """Compute largest base FOV matching target_aspect that stays inside bounds under tilt."""
    if orig_w / orig_h >= target_aspect:
        fit_h = float(orig_h)
        fit_w = fit_h * target_aspect
    else:
        fit_w = float(orig_w)
        fit_h = fit_w / target_aspect

    a = math.radians(abs(max_tilt_deg))
    cos_a = math.cos(a)
    sin_a = math.sin(a)
    rot_w = fit_w * cos_a + fit_h * sin_a
    rot_h = fit_w * sin_a + fit_h * cos_a

    rot_scale = min(orig_w / rot_w, orig_h / rot_h) * pad_ratio
    return fit_w * rot_scale, fit_h * rot_scale


def clamp_camera_target(target_x, target_y, orig_w, orig_h, fov_w, fov_h, max_tilt_deg):
    """Clamp camera target center so the rotated FOV stays inside the source image."""
    a = math.radians(abs(max_tilt_deg))
    half_w = 0.5 * (fov_w * math.cos(a) + fov_h * math.sin(a))
    half_h = 0.5 * (fov_w * math.sin(a) + fov_h * math.cos(a))

    min_x = min(half_w, orig_w / 2.0)
    max_x = max(orig_w - half_w, orig_w / 2.0)
    min_y = min(half_h, orig_h / 2.0)
    max_y = max(orig_h - half_h, orig_h / 2.0)

    return (
        min(max(target_x, min_x), max_x),
        min(max(target_y, min_y), max_y),
    )


def _gaussian_mask(src_x, src_y, cx, cy, sx, sy):
    return np.exp(-(((src_x - cx) / sx) ** 2 + ((src_y - cy) / sy) ** 2) / 2.0)


def _compute_sample_coords(
    effect,
    theta,
    t_cycle,
    orig_w,
    orig_h,
    base_w,
    base_h,
    focus_x,
    focus_y,
    intensity,
    u,
    v,
):
    """Compute (sample_x, sample_y) in source image coordinates for one frame."""
    cfg = EFFECT_PARAMS[effect]
    cycle = 1.0 - t_cycle if cfg["reverse_cycle"] else t_cycle

    cam_x_start = orig_w / 2.0
    cam_y_start = orig_h / 2.0
    fx_px = focus_x * orig_w
    fy_px = focus_y * orig_h
    min_dim = float(min(orig_w, orig_h))

    max_zoom = 1.0 + cfg["zoom_delta"] * intensity
    zoom = max_zoom if cfg["static_zoom"] else 1.0 + cfg["zoom_delta"] * intensity * cycle
    max_tilt = cfg["max_tilt"] * intensity
    tilt_deg = max_tilt * math.sin(theta)
    pan_rate = cfg["pan_rate"]

    raw_target_x = cam_x_start + (fx_px - cam_x_start) * pan_rate
    raw_target_y = cam_y_start + (fy_px - cam_y_start) * pan_rate
    safe_target_x, safe_target_y = clamp_camera_target(
        raw_target_x,
        raw_target_y,
        orig_w,
        orig_h,
        base_w / max_zoom,
        base_h / max_zoom,
        max_tilt,
    )

    cam_x = cam_x_start + (safe_target_x - cam_x_start) * cycle
    cam_y = cam_y_start + (safe_target_y - cam_y_start) * cycle

    if effect == "float":
        max_shift_x = max(0.0, (orig_w - base_w / zoom) * 0.35)
        max_shift_y = max(0.0, (orig_h - base_h / zoom) * 0.45)
        cam_x += min(0.012 * orig_w * intensity, max_shift_x) * math.sin(theta)
        cam_y += min(0.018 * orig_h * intensity, max_shift_y) * math.sin(2.0 * theta)

    tilt_rad = math.radians(tilt_deg)
    cos_t = math.cos(tilt_rad)
    sin_t = math.sin(tilt_rad)

    fov_w = base_w / zoom
    fov_h = base_h / zoom

    u_rot = u * cos_t - v * sin_t
    v_rot = u * sin_t + v * cos_t

    src_x = cam_x + u_rot * fov_w
    src_y = cam_y + v_rot * fov_h

    dx = 0.0
    dy = 0.0

    if effect in ("cinematic", "breathe"):
        sigma = 0.28 * min_dim
        mask = _gaussian_mask(src_x, src_y, fx_px, fy_px, sigma, sigma)
        amp = (0.018 if effect == "breathe" else 0.010) * intensity * math.sin(theta)
        dx = -(src_x - fx_px) * amp * mask
        dy = -(src_y - fy_px) * amp * mask + (0.004 * min_dim * intensity * math.sin(theta)) * mask
    elif effect == "sway":
        nx = np.clip(src_x / orig_w, 0.0, 1.0)
        ny = np.clip(src_y / orig_h, 0.0, 1.0)
        envelope = np.sin(math.pi * nx) * np.sin(math.pi * ny)
        wave_amp = 0.008 * min_dim * intensity
        dx = wave_amp * envelope * np.sin(theta + 2.0 * math.pi * ny)
        dy = 0.6 * wave_amp * envelope * np.cos(theta + 2.0 * math.pi * nx)

    sample_x = np.clip(src_x + dx, 0.0, orig_w - 1.0)
    sample_y = np.clip(src_y + dy, 0.0, orig_h - 1.0)
    return sample_x, sample_y


def convert_image_bytes_to_gif(
    image_bytes,
    effect="cinematic",
    focus_x=0.5,
    focus_y=0.5,
    intensity=1.0,
    num_frames=36,
    fps=20,
    max_size=640,
    aspect="original",
    bg_color="#ffffff",
):
    """Convert raw JPEG/PNG bytes into optimized animated GIF bytes and metadata."""
    if effect not in EFFECT_PARAMS:
        raise ValueError(f"Unsupported effect: {effect}")
    if not (2 <= num_frames <= 72):
        raise ValueError("num_frames must be between 2 and 72.")
    if not (1 <= fps <= 30):
        raise ValueError("fps must be between 1 and 30.")
    if not (0.0 <= intensity <= 2.5):
        raise ValueError("intensity must be between 0.0 and 2.5.")
    if not (100 <= max_size <= 1000):
        raise ValueError("max_size must be between 100 and 1000.")

    t_start = time.time()
    orig_img = load_image_from_bytes(image_bytes, bg_color=bg_color)
    orig_w, orig_h = orig_img.size
    orig_arr = np.array(orig_img, dtype=np.float32)

    target_w, target_h = resolve_output_size(orig_w, orig_h, max_size=max_size, aspect=aspect)
    cfg = EFFECT_PARAMS[effect]
    max_tilt = cfg["max_tilt"] * intensity
    base_w, base_h = compute_safe_fov(
        orig_w, orig_h, target_w / target_h, max_tilt, pad_ratio=cfg["pad_ratio"]
    )

    out_y, out_x = np.mgrid[0:target_h, 0:target_w].astype(np.float32)
    u = (out_x - (target_w / 2.0)) / target_w
    v = (out_y - (target_h / 2.0)) / target_h

    fx = min(max(float(focus_x), 0.0), 1.0)
    fy = min(max(float(focus_y), 0.0), 1.0)

    frames_rgb = []
    for i in range(num_frames):
        theta = 2.0 * math.pi * i / num_frames
        t_cycle = 0.5 * (1.0 - math.cos(theta))

        sample_x, sample_y = _compute_sample_coords(
            effect=effect,
            theta=theta,
            t_cycle=t_cycle,
            orig_w=orig_w,
            orig_h=orig_h,
            base_w=base_w,
            base_h=base_h,
            focus_x=fx,
            focus_y=fy,
            intensity=intensity,
            u=u,
            v=v,
        )

        coords = np.array([sample_y, sample_x])
        frame_rgb = np.empty((target_h, target_w, 3), dtype=np.uint8)
        for c in range(3):
            ch = scipy.ndimage.map_coordinates(
                orig_arr[:, :, c], coords, order=2, mode="nearest"
            )
            frame_rgb[:, :, c] = np.clip(ch, 0.0, 255.0).astype(np.uint8)

        frames_rgb.append(Image.fromarray(frame_rgb))

    key_indices = sorted(set(np.linspace(0, num_frames - 1, min(4, num_frames), dtype=int).tolist()))
    palette_sheet = Image.new("RGB", (target_w, target_h * len(key_indices)))
    for idx, f_idx in enumerate(key_indices):
        palette_sheet.paste(frames_rgb[f_idx], (0, idx * target_h))

    shared_palette = palette_sheet.quantize(colors=256, method=Image.Quantize.MAXCOVERAGE)
    quantized_frames = [
        f.quantize(palette=shared_palette, dither=Image.Dither.NONE)
        for f in frames_rgb
    ]

    duration_per_frame = max(20, round(1000 / fps))
    out_buf = io.BytesIO()
    quantized_frames[0].save(
        out_buf,
        format="GIF",
        save_all=True,
        append_images=quantized_frames[1:],
        optimize=True,
        duration=duration_per_frame,
        loop=0,
    )
    gif_bytes = out_buf.getvalue()
    elapsed = round(time.time() - t_start, 2)

    return gif_bytes, {
        "width": target_w,
        "height": target_h,
        "frames": num_frames,
        "fps": fps,
        "size_bytes": len(gif_bytes),
        "render_seconds": elapsed,
    }
