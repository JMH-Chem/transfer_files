"""새 화면(일반 사용자용)의 색·글꼴·모양, 그리고 코드로 그린 선 아이콘.

아이콘은 이모지 대신 단순한 선 그림(SVG)으로 그린다. 이모지는 PC·글꼴마다 다르게 보이거나 네모로 깨질 수 있다.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

PRIMARY = "#2563EB"
PRIMARY_DARK = "#1D4ED8"
PRIMARY_SOFT = "#EAF1FE"
BG = "#F4F6FA"
SURFACE = "#FFFFFF"
BORDER = "#E2E7EF"
TEXT = "#1F2937"
MUTED = "#6B7280"
FAINT = "#9CA3AF"
SUCCESS = "#16A34A"
DANGER = "#DC2626"
WARNING = "#B45309"

FONT_FAMILIES = ["Malgun Gothic", "맑은 고딕", "Apple SD Gothic Neo", "Noto Sans CJK KR", "Noto Sans KR", "NanumGothic",
                 "Segoe UI"]

# 24×24 선 아이콘 (stroke 색은 그릴 때 정한다). FILL 은 채우는 부분의 색 자리.
ICONS: dict[str, str] = {
    "upload": '<path d="M12 15V4M7 9l5-5 5 5"/><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
    "music": '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    "film": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
    "image": '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="M21 15l-5-5L5 21"/>',
    "file": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
    "doc": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>'
           '<path d="M8 13h8M8 17h5"/>',
    "pdf": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>'
           '<rect x="7" y="12.5" width="10" height="5" rx="1"/>',
    "slides": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M12 16v4M8 20h8M7 12l3-3 2 2 4-4"/>',
    "table": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M9 4v16"/>',
    "text": '<path d="M5 6h14M5 10h14M5 14h14M5 18h9"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    "merge": '<path d="M6 3v4c0 3.5 6 4.5 6 9v5M18 3v4c0 3.5-6 4.5-6 9"/><path d="M9 18l3 3 3-3"/>',
    "split": '<path d="M12 3v5c0 4.5-6 5.5-6 9v4M12 8c0 4.5 6 5.5 6 9v4"/><path d="M9 6l3-3 3 3"/>',
    "compress": '<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/>',
    "resize": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M3 14V5a2 2 0 0 1 2-2h9"/>'
              '<path d="M9 9L4 4"/>',
    "scissors": '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M8.6 7.6L20 19M8.6 16.4L20 5"/>',
    "gif": '<path d="M4 12a8 8 0 0 1 13.7-5.6M20 12a8 8 0 0 1-13.7 5.6"/><path d="M18 3v4h-4M6 21v-4h4"/>',
    "swap": '<path d="M7 7h13M16 3l4 4-4 4M17 17H4M8 13l-4 4 4 4"/>',
    "subtitle": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 11h3M13 11h4M7 15h7M16 15h1"/>',
    "pages": '<rect x="4" y="3" width="11" height="14" rx="1.5"/><path d="M9 21h9a2 2 0 0 0 2-2V8"/>'
             '<path d="M7 8h5M7 11h5"/>',
    "rotate": '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "unlock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.7-1.5"/>',
    "wand": '<path d="M4 20L15 9"/><path d="M15 3l1 2.5 2.5 1-2.5 1L15 10l-1-2.5-2.5-1 2.5-1z"/>'
            '<path d="M19.5 12.5l.5 1.3 1.3.5-1.3.5-.5 1.2-.5-1.2-1.2-.5 1.2-.5z"/>',
    "gear": '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/>'
            '<circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    "back": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "x": '<path d="M7 7l10 10M17 7L7 17"/>',
    "check-circle": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16.2 9.5"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "alert": '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.4v.1"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "sort": '<path d="M7 4v16M4 17l3 3 3-3M14 6h6M14 11h4M14 16h2"/>',
    "play": '<path d="M8 5.5v13l10.5-6.5z" fill="FILL"/>',
    "grip": '<path d="M9 6h.01M9 12h.01M9 18h.01M15 6h.01M15 12h.01M15 18h.01" stroke-width="3"/>',
}


def svg(name: str, color: str = PRIMARY, width: float = 1.8) -> str:
    body = ICONS.get(name, ICONS["file"]).replace("FILL", color)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


def _ratio() -> float:
    app = QGuiApplication.instance()
    return max(2.0, app.devicePixelRatio() if app else 2.0)  # 항상 2배 이상으로 그려 고해상도 화면에서도 선명하게


def pixmap(name: str, size: int = 24, color: str = PRIMARY, width: float = 1.8) -> QPixmap:
    ratio = _ratio()
    pm = QPixmap(int(size * ratio), int(size * ratio))
    pm.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg(name, color, width).encode("utf-8")))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, pm.width(), pm.height()))
    painter.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: str = PRIMARY, size: int = 24) -> QIcon:
    result = QIcon()
    result.addPixmap(pixmap(name, size, color), QIcon.Mode.Normal)
    result.addPixmap(pixmap(name, size, FAINT), QIcon.Mode.Disabled)
    return result


QSS = """
QWidget#Page { background: %(BG)s; }
QLabel { color: %(TEXT)s; }
QLabel[role="h1"] { font-size: 22px; font-weight: 700; }
QLabel[role="h2"] { font-size: 16px; font-weight: 700; }
QLabel[role="h3"] { font-size: 14px; font-weight: 700; }
QLabel[role="muted"] { color: %(MUTED)s; }
QLabel[role="error"] { color: %(DANGER)s; font-weight: 600; }

QPushButton#Primary {
    background: %(PRIMARY)s; color: white; border: none; border-radius: 10px;
    padding: 11px 22px; font-size: 15px; font-weight: 700;
}
QPushButton#Primary:hover { background: %(PRIMARY_DARK)s; }
QPushButton#Primary:disabled { background: #B7C8EE; color: #F3F6FD; }
QPushButton#Secondary {
    background: %(SURFACE)s; color: %(TEXT)s; border: 1px solid %(BORDER)s; border-radius: 9px;
    padding: 8px 14px; font-weight: 600;
}
QPushButton#Secondary:hover { border-color: %(PRIMARY)s; color: %(PRIMARY)s; }
QPushButton#Secondary:disabled { color: %(FAINT)s; }
QPushButton#Link {
    background: transparent; border: none; color: %(PRIMARY)s; font-weight: 600; padding: 6px 4px; text-align: left;
}
QPushButton#Link:hover { color: %(PRIMARY_DARK)s; text-decoration: underline; }

QFrame#DropZone {
    background: #FAFCFF; border: 2px dashed #BFD2F8; border-radius: 18px;
}
QFrame#DropZone[dragging="true"] { background: %(PRIMARY_SOFT)s; border-color: %(PRIMARY)s; }

QPushButton#Shortcut {
    background: %(SURFACE)s; color: %(TEXT)s; border: 1px solid %(BORDER)s; border-radius: 12px;
    padding: 12px 14px; font-size: 14px; font-weight: 600; text-align: left;
}
QPushButton#Shortcut:hover { border-color: %(PRIMARY)s; background: #FBFDFF; }

QPushButton#ActionCard {
    background: %(SURFACE)s; border: 1px solid %(BORDER)s; border-radius: 14px; text-align: left;
}
QPushButton#ActionCard:hover { border-color: #9DBAF5; }
QPushButton#ActionCard:checked { border: 2px solid %(PRIMARY)s; background: #F6F9FF; }
QPushButton#ActionCard:disabled { background: #F7F8FA; border: 1px dashed %(BORDER)s; }
QLabel#CardIcon { background: %(PRIMARY_SOFT)s; border-radius: 12px; }
QLabel#CardTitle { font-size: 15px; font-weight: 700; }
QLabel#CardTitle:disabled { color: %(FAINT)s; }
QLabel#CardDesc { color: %(MUTED)s; font-size: 12px; }
QLabel#CardDesc[warn="true"] { color: %(WARNING)s; }

QPushButton#Pill {
    background: %(SURFACE)s; color: %(TEXT)s; border: 1px solid %(BORDER)s; border-radius: 12px;
    padding: 5px 14px; font-weight: 600; min-height: 16px;
}
QPushButton#Pill:hover { border-color: %(PRIMARY)s; }
QPushButton#Pill:checked { background: %(PRIMARY)s; color: white; border-color: %(PRIMARY)s; }

QFrame#Panel { background: %(SURFACE)s; border: 1px solid %(BORDER)s; border-radius: 14px; }
QFrame#Bottom { background: %(SURFACE)s; border-top: 1px solid %(BORDER)s; }

QListWidget#Files {
    background: %(SURFACE)s; border: 1px solid %(BORDER)s; border-radius: 12px; padding: 4px; outline: none;
}
QWidget#StatusRow { border-bottom: 1px solid #EEF1F5; }

QLineEdit {
    background: %(SURFACE)s; border: 1px solid %(BORDER)s; border-radius: 8px; padding: 7px 10px;
    selection-background-color: %(PRIMARY)s;
}
QLineEdit:focus { border-color: %(PRIMARY)s; }

QProgressBar {
    background: #E5EAF3; border: none; border-radius: 6px; height: 12px; text-align: center; color: transparent;
}
QProgressBar::chunk { background: %(PRIMARY)s; border-radius: 6px; }

QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #CBD3DF; border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #A9B4C4; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QRadioButton { spacing: 8px; padding: 4px 0; }
"""


def apply(app) -> None:
    """앱 전체에 밝은 색 구성·글꼴·모양을 적용한다 (Windows 가 어두운 모드여도 같은 모양으로)."""
    app.setStyle("Fusion")
    palette = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, BG), (QPalette.ColorRole.Base, SURFACE), (QPalette.ColorRole.AlternateBase, "#F8FAFC"),
        (QPalette.ColorRole.Text, TEXT), (QPalette.ColorRole.WindowText, TEXT), (QPalette.ColorRole.ButtonText, TEXT),
        (QPalette.ColorRole.Button, SURFACE), (QPalette.ColorRole.Highlight, PRIMARY),
        (QPalette.ColorRole.HighlightedText, "#FFFFFF"), (QPalette.ColorRole.ToolTipBase, SURFACE),
        (QPalette.ColorRole.ToolTipText, TEXT), (QPalette.ColorRole.PlaceholderText, FAINT),
    ):
        palette.setColor(role, QColor(color))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(FAINT))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor(FAINT))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(FAINT))
    app.setPalette(palette)
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPixelSize(13)
    app.setFont(font)
    tokens = {k: v for k, v in globals().items() if k.isupper() and isinstance(v, str)}
    app.setStyleSheet(QSS % tokens)
