"""Génère les icônes de l'app (PNG) sans dépendance : python scripts/make_icons.py."""

import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "site" / "icons"
BG = (13, 17, 23)
BAR = (88, 166, 255)
LINE = (63, 185, 80)


def png(width: int, height: int, pixels: list[bytes]) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    raw = b"".join(b"\x00" + row for row in pixels)
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = chunk(b"IDAT", zlib.compress(raw, 9))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + idat + chunk(b"IEND", b"")


def icon(n: int) -> bytes:
    """Trois barres montantes et une ligne de tendance, sur fond sombre."""
    img = [[BG] * n for _ in range(n)]
    base, left, width, gap = int(0.76 * n), int(0.2 * n), int(0.15 * n), int(0.075 * n)
    for i, h in enumerate((0.22, 0.36, 0.52)):
        x0 = left + i * (width + gap)
        for y in range(base - int(h * n), base):
            for x in range(x0, x0 + width):
                img[y][x] = BAR
    # ligne de tendance au-dessus des barres
    x_a, y_a, x_b, y_b = int(0.18 * n), int(0.46 * n), int(0.82 * n), int(0.16 * n)
    thick = max(2, n // 40)
    for x in range(x_a, x_b + 1):
        y = y_a + (y_b - y_a) * (x - x_a) / (x_b - x_a)
        for dy in range(-thick, thick + 1):
            yy = int(y) + dy
            if 0 <= yy < n:
                img[yy][x] = LINE
    return png(n, n, [bytes(c for px in row for c in px) for row in img])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for size in (180, 192, 512):
        (OUT / f"icon-{size}.png").write_bytes(icon(size))
        print(OUT / f"icon-{size}.png")


if __name__ == "__main__":
    main()
