from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

from .config import APP_ROOT

ICON_PATH = APP_ROOT / "assets" / "devdock.ico"


def ensure_icon(path: Path = ICON_PATH) -> Path:
    """Generate a clean dark-prism dock icon (.ico) using Pillow if missing."""
    if path.exists():
        return path

    path.parent.mkdir(parents=True, exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded dark base with subtle cyan-indigo accent border
    margin = 14
    draw.rounded_rectangle(
        [margin, margin, size - margin, size - margin],
        radius=54,
        fill=(15, 19, 30, 255),
        outline=(74, 158, 255, 220),
        width=8,
    )

    # Inner dock bar
    draw.rounded_rectangle(
        [44, 166, size - 44, 212],
        radius=20,
        fill=(28, 36, 56, 255),
        outline=(99, 179, 255, 150),
        width=3,
    )

    # Three glowing status/app blocks above dock
    blocks = [
        ((48, 58, 108, 144), (56, 189, 248, 255)),   # Sky
        ((118, 44, 180, 144), (129, 140, 248, 255)), # Indigo
        ((190, 74, 214, 144), (52, 211, 153, 255)),  # Emerald
    ]
    for box, color in blocks:
        draw.rounded_rectangle(box, radius=14, fill=color)

    # Three tiny indicator dots on dock bar
    for cx, color in [(84, (52, 211, 153, 255)), (128, (56, 189, 248, 255)), (172, (167, 139, 250, 255))]:
        draw.ellipse([cx - 8, 181, cx + 8, 197], fill=color)

    img.save(path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    return path
