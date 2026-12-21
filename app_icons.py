# -*- coding: utf-8 -*-
"""
Line icons drawn with QPainter, so they look the same on Windows and on the
Raspberry Pi (no icon files, no emoji fonts needed) and stay sharp at any
UI scale.

    pixmap("search", "#475569", 20)   -> QPixmap
    qicon("back", "#0F172A", 18)      -> QIcon
    avatar(name, 56)                  -> round initials avatar (QPixmap)
    save_png("chevron-down", ...)     -> file path (for stylesheet url())
"""

import hashlib
import os
import tempfile

from PyQt5.QtCore import Qt, QPointF, QRectF
from PyQt5.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QFont

_SUPERSAMPLE = 2  # draw at 2x, then let Qt scale down: smooth on any screen


def _pen(color, width):
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _draw(p, name, s, color):
    """Draw icon `name` in a box of size s (all coordinates are fractions of s)."""
    w = max(1.6, s * 0.085)
    p.setPen(_pen(color, w))
    p.setBrush(Qt.NoBrush)

    def pt(x, y):
        return QPointF(x * s, y * s)

    def line(x1, y1, x2, y2):
        p.drawLine(pt(x1, y1), pt(x2, y2))

    def rrect(x, y, rw, rh, r):
        p.drawRoundedRect(QRectF(x * s, y * s, rw * s, rh * s), r * s, r * s)

    def poly(*points, close=False):
        path = QPainterPath(pt(*points[0]))
        for xy in points[1:]:
            path.lineTo(pt(*xy))
        if close:
            path.closeSubpath()
        p.drawPath(path)

    if name == "search":
        p.drawEllipse(QRectF(0.16 * s, 0.16 * s, 0.5 * s, 0.5 * s))
        line(0.59, 0.59, 0.84, 0.84)
    elif name == "back":
        poly((0.62, 0.2), (0.32, 0.5), (0.62, 0.8))
    elif name == "chevron-right":
        poly((0.38, 0.2), (0.68, 0.5), (0.38, 0.8))
    elif name == "chevron-down":
        poly((0.22, 0.38), (0.5, 0.66), (0.78, 0.38))
    elif name == "scan":
        for (x, y, dx, dy) in ((0.14, 0.14, 1, 1), (0.86, 0.14, -1, 1), (0.14, 0.86, 1, -1), (0.86, 0.86, -1, -1)):
            poly((x, y + dy * 0.22), (x, y), (x + dx * 0.22, y))
        line(0.26, 0.5, 0.74, 0.5)
    elif name == "pill":
        p.save()
        p.translate(0.5 * s, 0.5 * s)
        p.rotate(-45)
        rect = QRectF(-0.4 * s, -0.17 * s, 0.8 * s, 0.34 * s)
        p.drawRoundedRect(rect, 0.17 * s, 0.17 * s)
        p.drawLine(QPointF(0, -0.17 * s), QPointF(0, 0.17 * s))
        p.restore()
    elif name == "plus-box":
        rrect(0.14, 0.14, 0.72, 0.72, 0.16)
        line(0.5, 0.32, 0.5, 0.68)
        line(0.32, 0.5, 0.68, 0.5)
    elif name == "plus":
        line(0.5, 0.2, 0.5, 0.8)
        line(0.2, 0.5, 0.8, 0.5)
    elif name == "list":
        for y in (0.28, 0.5, 0.72):
            p.drawPoint(pt(0.2, y))
            line(0.36, y, 0.82, y)
    elif name == "alert":
        poly((0.5, 0.14), (0.88, 0.82), (0.12, 0.82), close=True)
        line(0.5, 0.4, 0.5, 0.58)
        p.drawPoint(pt(0.5, 0.7))
    elif name == "shield":
        poly((0.5, 0.12), (0.82, 0.24), (0.8, 0.52), (0.5, 0.88), (0.2, 0.52), (0.18, 0.24), close=True)
        poly((0.36, 0.5), (0.47, 0.61), (0.66, 0.4))
    elif name == "user":
        p.drawEllipse(QRectF(0.34 * s, 0.14 * s, 0.32 * s, 0.32 * s))
        path = QPainterPath(pt(0.18, 0.86))
        path.cubicTo(pt(0.2, 0.56), pt(0.8, 0.56), pt(0.82, 0.86))
        p.drawPath(path)
    elif name == "lock":
        rrect(0.2, 0.44, 0.6, 0.42, 0.08)
        path = QPainterPath(pt(0.32, 0.44))
        path.lineTo(pt(0.32, 0.32))
        path.arcTo(QRectF(0.32 * s, 0.14 * s, 0.36 * s, 0.36 * s), 180, -180)
        path.lineTo(pt(0.68, 0.44))
        p.drawPath(path)
        line(0.5, 0.6, 0.5, 0.7)
    elif name == "printer":
        rrect(0.14, 0.38, 0.72, 0.32, 0.06)
        poly((0.3, 0.38), (0.3, 0.14), (0.7, 0.14), (0.7, 0.38))
        rrect(0.3, 0.58, 0.4, 0.28, 0.02)
    elif name == "logout":
        poly((0.5, 0.18), (0.2, 0.18), (0.2, 0.82), (0.5, 0.82))
        line(0.4, 0.5, 0.86, 0.5)
        poly((0.7, 0.34), (0.86, 0.5), (0.7, 0.66))
    elif name == "id-card":
        rrect(0.1, 0.22, 0.8, 0.56, 0.08)
        p.drawEllipse(QRectF(0.2 * s, 0.36 * s, 0.18 * s, 0.18 * s))
        line(0.2, 0.66, 0.4, 0.66)
        line(0.5, 0.4, 0.78, 0.4)
        line(0.5, 0.54, 0.72, 0.54)
    elif name == "check":
        poly((0.2, 0.52), (0.42, 0.74), (0.8, 0.3))
    elif name == "refresh":
        path = QPainterPath()
        path.arcMoveTo(QRectF(0.2 * s, 0.2 * s, 0.6 * s, 0.6 * s), 40)
        path.arcTo(QRectF(0.2 * s, 0.2 * s, 0.6 * s, 0.6 * s), 40, 290)
        p.drawPath(path)
        poly((0.62, 0.12), (0.76, 0.3), (0.56, 0.36))
    elif name == "box":
        poly((0.5, 0.12), (0.86, 0.3), (0.86, 0.7), (0.5, 0.88), (0.14, 0.7), (0.14, 0.3), close=True)
        poly((0.14, 0.3), (0.5, 0.48), (0.86, 0.3))
        line(0.5, 0.48, 0.5, 0.88)
    elif name == "clinic":
        rrect(0.14, 0.14, 0.72, 0.72, 0.2)
        line(0.5, 0.3, 0.5, 0.7)
        line(0.3, 0.5, 0.7, 0.5)
    elif name == "trash":
        line(0.18, 0.28, 0.82, 0.28)
        poly((0.4, 0.28), (0.42, 0.16), (0.58, 0.16), (0.6, 0.28))
        poly((0.26, 0.28), (0.3, 0.86), (0.7, 0.86), (0.74, 0.28))
    elif name == "edit":
        poly((0.2, 0.8), (0.24, 0.62), (0.66, 0.2), (0.8, 0.34), (0.38, 0.76), close=True)


def pixmap(name, color="#0F172A", size=20):
    size = max(8, int(size))
    pm = QPixmap(size * _SUPERSAMPLE, size * _SUPERSAMPLE)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    _draw(p, name, size * _SUPERSAMPLE, color)
    p.end()
    pm.setDevicePixelRatio(_SUPERSAMPLE)
    return pm


def qicon(name, color="#0F172A", size=20):
    icon = QIcon()
    icon.addPixmap(pixmap(name, color, size), QIcon.Normal)
    icon.addPixmap(pixmap(name, "#94A3B8", size), QIcon.Disabled)
    return icon


def badge(name, fg, bg, size, radius_ratio=0.3):
    """Icon centred on a soft rounded square (menu tiles, dialog headers)."""
    size = int(size)
    pm = QPixmap(size * _SUPERSAMPLE, size * _SUPERSAMPLE)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    full = size * _SUPERSAMPLE
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(bg))
    p.drawRoundedRect(QRectF(0, 0, full, full), full * radius_ratio, full * radius_ratio)
    inner = full * 0.56
    p.translate((full - inner) / 2, (full - inner) / 2)
    _draw(p, name, inner, fg)
    p.end()
    pm.setDevicePixelRatio(_SUPERSAMPLE)
    return pm


# Soft background / strong foreground pairs for avatars.
_AVATAR_COLORS = [
    ("#E0E7FF", "#3730A3"), ("#DCFCE7", "#166534"), ("#FEF3C7", "#92400E"),
    ("#FCE7F3", "#9D174D"), ("#E0F2FE", "#075985"), ("#EDE9FE", "#5B21B6"),
    ("#FFE4E6", "#9F1239"), ("#CCFBF1", "#115E59"),
]


def initials(name):
    parts = [part for part in str(name or "").split() if part]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def avatar_colors(name):
    digest = hashlib.md5(str(name or "").strip().lower().encode("utf-8")).digest()
    return _AVATAR_COLORS[digest[0] % len(_AVATAR_COLORS)]


def avatar(name, size=48, family=None):
    """Round avatar with the person's initials (colour stable per name)."""
    size = int(size)
    bg, fg = avatar_colors(name)
    full = size * _SUPERSAMPLE
    pm = QPixmap(full, full)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(bg))
    p.drawEllipse(QRectF(0, 0, full, full))
    font = QFont(family) if family else QFont()
    font.setPixelSize(int(full * 0.38))
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor(fg))
    p.drawText(QRectF(0, 0, full, full), Qt.AlignCenter, initials(name))
    p.end()
    pm.setDevicePixelRatio(_SUPERSAMPLE)
    return pm


def save_png(name, color, size):
    """Write an icon to a cache folder and return its path (for QSS url())."""
    folder = os.path.join(tempfile.gettempdir(), "clinic_ui_icons")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{name}_{color.strip('#')}_{int(size)}.png")
    if not os.path.exists(path):
        pm = pixmap(name, color, size)
        pm.setDevicePixelRatio(1)
        pm.save(path, "PNG")
    return path.replace("\\", "/")
