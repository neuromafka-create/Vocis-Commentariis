"""App / tray icons — same mic glyph everywhere (tray, taskbar, desktop)."""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPixmap

from utils.paths import icons_dir

# Standard Windows icon sizes (taskbar, alt-tab, desktop, title bar)
_ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def _mic_path(cx: float, cy: float, scale: float = 1.0) -> QPainterPath:
    path = QPainterPath()
    body = QRectF(cx - 6 * scale, cy - 14 * scale, 12 * scale, 20 * scale)
    path.addRoundedRect(body, 6 * scale, 6 * scale)
    path.moveTo(cx - 10 * scale, cy + 6 * scale)
    path.cubicTo(
        cx - 10 * scale,
        cy + 16 * scale,
        cx + 10 * scale,
        cy + 16 * scale,
        cx + 10 * scale,
        cy + 6 * scale,
    )
    path.moveTo(cx, cy + 16 * scale)
    path.lineTo(cx, cy + 22 * scale)
    path.moveTo(cx - 8 * scale, cy + 22 * scale)
    path.lineTo(cx + 8 * scale, cy + 22 * scale)
    return path


def paint_status_pixmap(recording: bool = False, size: int = 64) -> QPixmap:
    """Render the tray/app glyph at a given pixel size."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    bg = QColor("#c62828" if recording else "#37474f")
    painter.setBrush(bg)
    painter.setPen(Qt.PenStyle.NoPen)
    margin = size * 0.06
    painter.drawEllipse(QRectF(margin, margin, size - 2 * margin, size - 2 * margin))

    painter.setPen(QColor("#ffffff"))
    painter.setBrush(QColor("#ffffff"))
    scale = size / 64.0
    path = _mic_path(size / 2, size / 2 - 2 * scale, scale=scale)
    painter.drawPath(path)

    if recording:
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(
            QPointF(size * 0.72, size * 0.28),
            size * 0.08,
            size * 0.08,
        )

    painter.end()
    return pm


def make_status_icon(recording: bool = False, size: int = 64) -> QIcon:
    """Tray icon (single size is enough; OS scales)."""
    return QIcon(paint_status_pixmap(recording=recording, size=size))


def _pixmap_to_png_bytes(pm: QPixmap) -> bytes:
    image = pm.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def write_multi_size_ico(path: Path, recording: bool = False) -> None:
    """
    Write a multi-resolution .ico (PNG-compressed entries) for shortcuts / taskbar.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    entries: list[tuple[int, bytes]] = []
    for size in _ICON_SIZES:
        pm = paint_status_pixmap(recording=recording, size=size)
        entries.append((size, _pixmap_to_png_bytes(pm)))

    # ICONDIR + ICONDIRENTRY[] + image data
    count = len(entries)
    header = struct.pack("<HHH", 0, 1, count)  # reserved, type=icon, count
    offset = 6 + 16 * count
    dir_entries = bytearray()
    payloads = bytearray()

    for size, png in entries:
        w = 0 if size >= 256 else size
        h = 0 if size >= 256 else size
        dir_entries += struct.pack(
            "<BBBBHHII",
            w,
            h,
            0,  # color palette
            0,  # reserved
            1,  # color planes
            32,  # bits per pixel
            len(png),
            offset,
        )
        payloads += png
        offset += len(png)

    path.write_bytes(header + dir_entries + payloads)


def ico_path() -> Path:
    return icons_dir() / "vocis.ico"


def ensure_app_ico() -> Path:
    """Create resources/icons/vocis.ico if missing or outdated marker not used — always refresh if absent."""
    path = ico_path()
    if not path.exists() or path.stat().st_size < 100:
        write_multi_size_ico(path, recording=False)
    return path


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    """
    Multi-size application icon (taskbar, title bar, alt-tab).
    Prefer .ico on disk so Windows shell (shortcuts) stays in sync.
    """
    path = ensure_app_ico()
    icon = QIcon(str(path))
    if not icon.isNull() and icon.availableSizes():
        return icon

    # Fallback: build from pixmaps in memory
    icon = QIcon()
    for size in _ICON_SIZES:
        icon.addPixmap(paint_status_pixmap(recording=False, size=size))
    return icon
