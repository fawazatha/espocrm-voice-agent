from pathlib import Path

from PIL import Image

import numpy as np
import sys

# Draws the picture behind the start screen: a ribbed green wall with late sun
# falling across it through a window and some leaves. Drawn here and not
# bought or downloaded, so nobody else has a claim on it.
#     uv run --with numpy --with pillow python web/art/render_wall.py web/src/assets/wall.webp

WIDTH = 2880
HEIGHT = 1800
# The soft blurs wrap around, so this much is drawn past each edge and cut off
MARGIN = 60
ROWS = HEIGHT + 2 * MARGIN
RIB_WIDTH = 60
PANEL_RIBS = 8
SEED = 11

SHADE = np.array([0.030, 0.052, 0.041])
WALL = np.array([0.150, 0.190, 0.130])
SUN = np.array([1.95, 1.22, 0.62])
SKY = np.array([0.15, 0.20, 0.20])


def blurred(field: np.ndarray, across: float, down: float) -> np.ndarray:
    """
    A soft blur by way of the frequencies, which wraps at the edges
    """
    rows = np.fft.fftfreq(field.shape[0])[:, None]
    columns = np.fft.rfftfreq(field.shape[1])[None, :]
    keep = np.exp(-2 * np.pi ** 2 * ((columns * across) ** 2 + (rows * down) ** 2))
    return np.fft.irfft2(np.fft.rfft2(field) * keep, s=field.shape)


def noise(random: np.random.Generator, across: float, down: float) -> np.ndarray:
    field = blurred(random.standard_normal((ROWS, WIDTH)), across, down)
    return field / field.std()


def leaves(random: np.random.Generator, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """
    Long leaves hanging off a few stems, as how much sun they block
    """
    blocked = np.zeros_like(x)
    for _ in range(7):
        stem_x = random.uniform(0.38, 1.02) * WIDTH
        stem_y = random.uniform(0.05, 0.55) * HEIGHT
        lean = random.uniform(0.25, 0.75)
        for leaf in range(13):
            along = leaf * 62
            center_x = stem_x - along * np.cos(lean)
            center_y = stem_y + along * np.sin(lean)
            turn = lean + (0.75 if leaf % 2 else -0.75) + random.normal(0, 0.15)
            length = random.uniform(80, 150)
            dx = x - center_x
            dy = y - center_y
            long_way = (-dx * np.cos(turn) + dy * np.sin(turn)) / length
            short_way = (dx * np.sin(turn) + dy * np.cos(turn)) / (length * 0.2)
            blocked = np.maximum(blocked, long_way ** 2 + short_way ** 2 < 1)

    return blocked.astype(float)


def sunlight(random: np.random.Generator, x: np.ndarray, y: np.ndarray, depth: np.ndarray) -> np.ndarray:
    """
    The window's light on the wall. A rib stands out, so the edge of the
    light falls a little further along on it than in the groove beside it.
    """
    shifted_x = x + depth * 34
    shifted_y = y - depth * 46
    slope = shifted_y + 0.50 * shifted_x
    panes = np.zeros_like(x)
    for start, end in [(2230, 2620), (2680, 3090), (3155, 3500)]:
        panes = np.maximum(panes, (slope > start) & (slope < end))

    side = shifted_x - 0.16 * shifted_y
    panes = panes * (side > 330) * (side < 2560)
    far = blurred(leaves(random, shifted_x, shifted_y - 560), 20, 20)
    near = blurred(leaves(random, shifted_x, shifted_y - 660), 8, 8)
    open_to_sun = (1 - 0.82 * far) * (1 - 0.7 * near)
    return np.clip(blurred(panes.astype(float), 7, 9), 0, 1) * np.clip(open_to_sun, 0, 1)


def render() -> Image.Image:
    random = np.random.default_rng(SEED)
    y, x = np.mgrid[0:ROWS, 0:WIDTH].astype(float)

    # 1. The shape of the wall: round ribs with a dark groove between them
    across = (x % RIB_WIDTH) / RIB_WIDTH * 2 - 1
    normal_x = across * 0.93
    normal_z = np.sqrt(1 - normal_x ** 2)
    groove = np.clip((1 - np.abs(across)) / 0.16, 0, 1) ** 0.6
    panel_edge = np.abs((x / RIB_WIDTH) % PANEL_RIBS - PANEL_RIBS / 2) > PANEL_RIBS / 2 - 0.035
    groove = groove * np.where(panel_edge, 0.25, 1)

    # 2. The paint: brushed along the ribs, and no two ribs quite alike
    brushed = noise(random, 0.8, 90) * 0.035 + noise(random, 2.5, 260) * 0.03
    rib_tone = random.normal(0, 0.05, WIDTH // RIB_WIDTH + 1)[(x // RIB_WIDTH).astype(int)]
    paint = WALL * (1 + brushed + rib_tone + noise(random, 300, 300) * 0.04)[..., None]

    # 3. The light: low sun from the left, and a dim cool room
    sun = sunlight(random, x, y, normal_z)
    facing_sun = np.clip(-normal_x * 0.62 + normal_z * 0.62, 0, None)
    shine = np.clip(-normal_x * 0.42 + normal_z * 0.905, 0, None) ** 60
    room = (0.34 + 0.66 * normal_z) * (0.95 - 0.45 * y / HEIGHT)
    bounce = blurred(sun, 210, 210)
    color = paint * SUN * (sun * facing_sun * 1.42)[..., None]
    color += SUN * (sun * shine * 0.04)[..., None]
    color += paint * SKY * (room * 1.05)[..., None] + SHADE * 0.22
    color += paint * SUN * (bounce * normal_z * 0.24)[..., None]
    color *= groove[..., None] * 0.9 + 0.1

    # 4. The camera: darker corners, a little glow, film grain
    corner = ((x / WIDTH - 0.5) ** 2 + (y / HEIGHT - 0.5) ** 2) * 0.75
    color *= (1 - corner)[..., None]
    glow = np.stack([blurred(color[..., channel], 26, 26) for channel in range(3)], axis=-1)
    color = color * 0.9 + glow * 0.16
    color = np.clip(color, 0, None)
    color = color / (1 + color * 0.28)
    encoded = np.clip(color, 0, 1) ** (1 / 2.2)
    encoded += (random.standard_normal((ROWS, WIDTH)) * 0.0075)[..., None]
    encoded = encoded[MARGIN:-MARGIN]
    return Image.fromarray((np.clip(encoded, 0, 1) * 255).astype(np.uint8))


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    render().save(target, quality=82, method=6)
    print(f"{target}: {target.stat().st_size / 1024:.0f} KB")
