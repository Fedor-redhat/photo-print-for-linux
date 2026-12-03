#!/usr/bin/env python3

import math
import os
import subprocess
import sys
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QRectF,
    QSettings,
    QSize,
    QSizeF,
    QStandardPaths,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontMetricsF,
    QIcon,
    QImage,
    QImageReader,
    QKeySequence,
    QPageLayout,
    QPageSize,
    QPainter,
    QPen,
    QPixmap,
    QTransform,
)
from PySide6.QtPrintSupport import (
    QPrintDialog,
    QPrintEngine,
    QPrinter,
    QPrinterInfo,
    QPrintPreviewDialog,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStyle,
    QVBoxLayout,
    QWidget,
)

APP_NAME = "Фотопечать"
APP_VERSION = "1.1"
APP_ID = "photoprint"
MM_TO_PT = 72.0 / 25.4

PAPER_SIZES = (
    ("A4", "A4 — 210 × 297 мм", QPageSize.PageSizeId.A4, None),
    ("A5", "A5 — 148 × 210 мм", QPageSize.PageSizeId.A5, None),
    ("A3", "A3 — 297 × 420 мм", QPageSize.PageSizeId.A3, None),
    ("Letter", "Letter — 216 × 279 мм", QPageSize.PageSizeId.Letter, None),
    ("Legal", "Legal — 216 × 356 мм", QPageSize.PageSizeId.Legal, None),
    ("10x15", "10 × 15 см", None, QSizeF(100, 150)),
    ("13x18", "13 × 18 см", None, QSizeF(130, 180)),
    ("20x30", "20 × 30 см", None, QSizeF(200, 300)),
)

LAYOUT_PRESETS = (
    ("1 фото на лист", 1),
    ("2 фото — по 1/2 листа", 2),
    ("4 фото — по 1/4 листа", 4),
    ("6 фото — по 1/6 листа", 6),
    ("9 фото — по 1/9 листа", 9),
    ("16 фото — по 1/16 листа", 16),
    ("Своя сетка", 0),
)

FIT_MODES = (
    ("Заполнить рамку (с обрезкой)", "cover"),
    ("Вписать целиком", "contain"),
    ("Растянуть", "stretch"),
)

ORIENTATIONS = (
    ("Как есть", "auto"),
    ("Портретная", "portrait"),
    ("Альбомная", "landscape"),
)

PAPER_TYPES = (
    ("auto", "Авто (по драйверу)", None, ()),
    ("plain", "Обычная бумага", "stationery", ("plain", "stationery", "normal paper")),
    ("glossy", "Глянцевая фотобумага", "photographic-glossy", ("glossy", "gloss")),
    ("matte", "Матовая фотобумага", "photographic-matte", ("matte",)),
    ("satin", "Полуглянцевая / сатин", "photographic-satin", ("satin", "semi-gloss", "semigloss", "silk")),
    ("photo", "Фотобумага (универсальная)", "photographic", ("photo", "photographic")),
    ("heavy", "Плотная бумага / картон", "stationery-heavy", ("heavy", "thick", "card", "cardstock", "board")),
    ("transparency", "Плёнка / прозрачная", "transparency", ("transparen", "film", "ohp", "acetate")),
)

PRINT_QUALITIES = (
    ("auto", "Авто (по драйверу)", None, ()),
    ("high", "Высокое", 1200, ("high", "best", "photo", "fine", "1200")),
    ("medium", "Среднее", 600, ("normal", "standard", "medium", "600")),
    ("economy", "Экономия", 300, ("draft", "fast", "economy", "toner save", "300")),
)

PPD_CHOICE_LABELS = {
    "plain": "Обычная бумага",
    "stationery": "Обычная бумага",
    "glossy": "Глянцевая фотобумага",
    "photoglossy": "Глянцевая фотобумага",
    "photo": "Фотобумага",
    "matte": "Матовая фотобумага",
    "photomatte": "Матовая фотобумага",
    "satin": "Сатин",
    "semi-gloss": "Полуглянцевая",
    "semigloss": "Полуглянцевая",
    "transparency": "Плёнка / прозрачная",
    "labels": "Этикетки",
    "envelope": "Конверты",
    "cardstock": "Плотная бумага",
    "heavy": "Плотная бумага",
}

FOLDER_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".jfif",
    ".png",
    ".bmp",
    ".gif",
    ".tif",
    ".tiff",
    ".webp",
    ".heic",
    ".heif",
    ".avif",
    ".jxl",
}

IMAGE_EXTENSIONS = sorted(
    {bytes(fmt).decode("ascii", "ignore").lower() for fmt in QImageReader.supportedImageFormats()}
)
IMAGE_FILTER = (
    "Изображения ("
    + " ".join(f"*.{ext}" for ext in IMAGE_EXTENSIONS if ext)
    + ");;Все файлы (*)"
)


@dataclass
class Photo:
    path: str
    rotation: int = 0
    orientation: str = "auto"


def page_size_for_key(key):
    for item in PAPER_SIZES:
        if item[0] != key:
            continue
        if item[2] is not None:
            return QPageSize(item[2])
        return QPageSize(item[3], QPageSize.Unit.Millimeter, item[1])
    return QPageSize(QPageSize.PageSizeId.A4)


def fit_rect(source_size, target):
    source_w = max(1.0, float(source_size.width()))
    source_h = max(1.0, float(source_size.height()))
    source_ratio = source_w / source_h
    target_ratio = target.width() / max(1.0, target.height())
    if source_ratio > target_ratio:
        width = target.width()
        height = width / source_ratio
    else:
        height = target.height()
        width = height * source_ratio
    return QRectF(
        target.center().x() - width / 2.0,
        target.center().y() - height / 2.0,
        width,
        height,
    )


def parse_lpoptions_options(text):
    result = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        head, tail = line.split(":", 1)
        if not head.strip():
            continue
        keyword = head.split("/", 1)[0].strip()
        choices = []
        for token in tail.split():
            token = token.strip()
            if token.startswith("*"):
                token = token[1:]
            if token and token.lower() != "custom":
                choices.append(token)
        if keyword and choices:
            result[keyword.lower()] = (keyword, choices)
    return result


def choice_number(value):
    digits = ""
    numbers = []
    for character in value:
        if character.isdigit():
            digits += character
        elif digits:
            numbers.append(int(digits))
            digits = ""
    if digits:
        numbers.append(int(digits))
    numbers = [number for number in numbers if number >= 72]
    return max(numbers) if numbers else None


class PhotoListWidget(QListWidget):
    filesDropped = Signal(list)
    deletePressed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setIconSize(QSize(92, 68))
        self.setSpacing(2)
        self.setUniformItemSizes(True)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)

    @staticmethod
    def _dropped_files(mime):
        if not mime.hasUrls():
            return []
        result = []
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if not path or not os.path.isfile(path):
                continue
            suffix = Path(path).suffix.lower()
            if suffix.lstrip(".") in IMAGE_EXTENSIONS or suffix in FOLDER_EXTENSIONS:
                result.append(path)
        return result

    def dragEnterEvent(self, event):
        if self._dropped_files(event.mimeData()):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._dropped_files(event.mimeData()):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        files = self._dropped_files(event.mimeData())
        if files:
            self.filesDropped.emit(files)
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete:
            self.deletePressed.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class PagePreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._paper = QSizeF(595.0, 842.0)
        self._page = 0
        self._renderer = None
        self.setMinimumSize(380, 380)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_page(self, paper_size, page, renderer):
        self._paper = QSizeF(paper_size)
        self._page = page
        self._renderer = renderer
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.fillRect(self.rect(), self.palette().color(self.backgroundRole()))

        margin = 26
        available = self.rect().adjusted(margin, margin, -margin, -margin)
        if available.width() <= 0 or available.height() <= 0:
            painter.end()
            return

        paper_w = max(1.0, self._paper.width())
        paper_h = max(1.0, self._paper.height())
        ratio = paper_w / paper_h
        if available.width() / available.height() > ratio:
            page_h = float(available.height())
            page_w = page_h * ratio
        else:
            page_w = float(available.width())
            page_h = page_w / ratio
        page_rect = QRectF(
            available.center().x() - page_w / 2.0,
            available.center().y() - page_h / 2.0,
            page_w,
            page_h,
        )

        painter.fillRect(page_rect.translated(6, 7), QColor(0, 0, 0, 55))
        painter.fillRect(page_rect, Qt.GlobalColor.white)

        if self._renderer is not None:
            painter.save()
            painter.translate(page_rect.topLeft())
            painter.scale(page_rect.width() / paper_w, page_rect.height() / paper_h)
            painter.setClipRect(QRectF(0, 0, paper_w, paper_h))
            self._renderer.paint_page(
                painter, QRectF(0, 0, paper_w, paper_h), self._page, False
            )
            painter.restore()

        painter.setPen(QPen(QColor(0, 0, 0, 75), 1))
        painter.drawRect(page_rect)

        if self._renderer is not None and not self._renderer.has_photos():
            painter.setPen(QColor(125, 125, 125))
            font = QFont(self.font())
            font.setPointSizeF(max(9.0, font.pointSizeF() + 3.0))
            painter.setFont(font)
            painter.drawText(
                page_rect.adjusted(24, 24, -24, -24),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "Добавьте фотографии,\nчтобы увидеть предпросмотр",
            )

        painter.end()


class MainWindow(QMainWindow):
    def __init__(self, paths=None):
        super().__init__()
        self.settings = QSettings("PhotoPrint", "PhotoPrint")
        self.current_page = 0
        self.page_bg = QColor("#ffffff")
        self._image_cache = OrderedDict()
        self._printer_option_cache = {}
        self._pending_paper_type = "auto"
        self._loading = True
        self._skip_save = False
        self._last_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.PicturesLocation
        ) or str(Path.home())
        self._build_actions()
        self._build_ui()
        self._build_menu()
        self._load_settings()
        self._loading = False
        self._refresh_paper_types(self._pending_paper_type)
        self._sync_grid_controls()
        self._refresh_preview()
        if paths:
            self.add_paths(paths)

    def _build_actions(self):
        self.act_add = QAction("Добавить фотографии…", self)
        self.act_add.setShortcut(QKeySequence(QKeySequence.StandardKey.Open))
        self.act_add.triggered.connect(self.add_dialog)

        self.act_add_folder = QAction("Добавить папку…", self)
        self.act_add_folder.triggered.connect(self.add_folder_dialog)

        self.act_preview = QAction("Предпросмотр печати", self)
        self.act_preview.setShortcut(QKeySequence("Ctrl+Shift+P"))
        self.act_preview.triggered.connect(self.show_print_preview)

        self.act_print = QAction("Печать…", self)
        self.act_print.setShortcut(QKeySequence(QKeySequence.StandardKey.Print))
        self.act_print.triggered.connect(self.print_photos)

        self.act_pdf = QAction("Сохранить в PDF…", self)
        self.act_pdf.triggered.connect(self.save_pdf)

        self.act_quit = QAction("Выход", self)
        self.act_quit.setShortcut(QKeySequence(QKeySequence.StandardKey.Quit))
        self.act_quit.triggered.connect(self.close)

        self.act_remove = QAction("Удалить выбранные", self)
        self.act_remove.triggered.connect(self.remove_selected)

        self.act_clear = QAction("Очистить список", self)
        self.act_clear.triggered.connect(self.clear_photos)

        self.act_rotate_left = QAction("Повернуть влево", self)
        self.act_rotate_left.setShortcut(QKeySequence("Ctrl+L"))
        self.act_rotate_left.triggered.connect(lambda: self.rotate_selected(-90))

        self.act_rotate_right = QAction("Повернуть вправо", self)
        self.act_rotate_right.setShortcut(QKeySequence("Ctrl+R"))
        self.act_rotate_right.triggered.connect(lambda: self.rotate_selected(90))

        self.act_reset_rotation = QAction("Сбросить поворот", self)
        self.act_reset_rotation.triggered.connect(self.reset_selected_rotation)

        self.act_up = QAction("Переместить вверх", self)
        self.act_up.setShortcut(QKeySequence("Alt+Up"))
        self.act_up.triggered.connect(lambda: self.move_selected(-1))

        self.act_down = QAction("Переместить вниз", self)
        self.act_down.setShortcut(QKeySequence("Alt+Down"))
        self.act_down.triggered.connect(lambda: self.move_selected(1))

        self.act_about = QAction("О программе", self)
        self.act_about.triggered.connect(self.show_about)

        for action in (self.act_add, self.act_print, self.act_preview, self.act_pdf,
                       self.act_remove, self.act_clear, self.act_rotate_left,
                       self.act_rotate_right, self.act_reset_rotation, self.act_up,
                       self.act_down, self.act_quit):
            self.addAction(action)

    def _build_menu(self):
        file_menu = self.menuBar().addMenu("Файл")
        file_menu.addAction(self.act_add)
        file_menu.addAction(self.act_add_folder)
        file_menu.addSeparator()
        file_menu.addAction(self.act_preview)
        file_menu.addAction(self.act_print)
        file_menu.addAction(self.act_pdf)
        file_menu.addSeparator()
        file_menu.addAction(self.act_quit)

        edit_menu = self.menuBar().addMenu("Правка")
        edit_menu.addAction(self.act_remove)
        edit_menu.addAction(self.act_clear)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_rotate_left)
        edit_menu.addAction(self.act_rotate_right)
        edit_menu.addAction(self.act_reset_rotation)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_up)
        edit_menu.addAction(self.act_down)

        help_menu = self.menuBar().addMenu("Справка")
        help_menu.addAction(self.act_about)

    def _build_ui(self):
        icon_path = Path(__file__).resolve().with_name("photoprint.svg")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setWindowTitle(f"{APP_NAME} — печать фотографий")
        self.resize(1380, 880)
        self.setMinimumSize(1060, 680)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.addWidget(self._build_left_panel())
        self.splitter.addWidget(self._build_center_panel())
        self.splitter.addWidget(self._build_right_panel())
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([300, 730, 350])
        self.setCentralWidget(self.splitter)
        self.statusBar().showMessage("Добавьте фотографии")

    def _build_left_panel(self):
        panel = QWidget(self)
        panel.setMinimumWidth(235)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 12, 8, 10)
        layout.setSpacing(8)

        title = QLabel("Фотографии", panel)
        title_font = QFont(title.font())
        title_font.setBold(True)
        title_font.setPointSizeF(title_font.pointSizeF() + 1.5)
        title.setFont(title_font)
        layout.addWidget(title)

        hint = QLabel("Добавьте файлы или перетащите их в список", panel)
        hint.setWordWrap(True)
        hint.setEnabled(False)
        layout.addWidget(hint)

        self.photo_list = PhotoListWidget(panel)
        self.photo_list.filesDropped.connect(self.add_paths)
        self.photo_list.deletePressed.connect(self.remove_selected)
        self.photo_list.itemSelectionChanged.connect(self.update_photo_controls)
        self.photo_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.photo_list.customContextMenuRequested.connect(self.show_list_menu)
        self.photo_list.model().rowsMoved.connect(self.on_order_changed)
        layout.addWidget(self.photo_list, 1)

        row = QHBoxLayout()
        self.btn_add = QPushButton("Добавить фото", panel)
        self.btn_add_folder = QPushButton("Папка", panel)
        row.addWidget(self.btn_add, 1)
        row.addWidget(self.btn_add_folder)
        layout.addLayout(row)

        row = QHBoxLayout()
        self.btn_remove = QPushButton("Удалить", panel)
        self.btn_clear = QPushButton("Очистить", panel)
        row.addWidget(self.btn_remove)
        row.addWidget(self.btn_clear)
        layout.addLayout(row)

        row = QHBoxLayout()
        self.btn_up = QPushButton("Выше", panel)
        self.btn_down = QPushButton("Ниже", panel)
        row.addWidget(self.btn_up)
        row.addWidget(self.btn_down)
        layout.addLayout(row)

        self.btn_add.clicked.connect(self.add_dialog)
        self.btn_add_folder.clicked.connect(self.add_folder_dialog)
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear.clicked.connect(self.clear_photos)
        self.btn_up.clicked.connect(lambda: self.move_selected(-1))
        self.btn_down.clicked.connect(lambda: self.move_selected(1))
        return panel

    def _build_center_panel(self):
        panel = QWidget(self)
        panel.setMinimumWidth(400)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 10, 4, 8)
        layout.setSpacing(6)

        header = QHBoxLayout()
        self.page_label = QLabel("Страница 1 из 1", panel)
        page_font = QFont(self.page_label.font())
        page_font.setBold(True)
        self.page_label.setFont(page_font)
        header.addWidget(self.page_label)
        header.addStretch(1)

        self.btn_prev = QPushButton(panel)
        self.btn_prev.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowLeft)
        )
        self.btn_prev.setToolTip("Предыдущая страница")
        self.btn_prev.setFixedWidth(38)
        self.btn_next = QPushButton(panel)
        self.btn_next.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowRight)
        )
        self.btn_next.setToolTip("Следующая страница")
        self.btn_next.setFixedWidth(38)
        header.addWidget(self.btn_prev)
        header.addWidget(self.btn_next)
        layout.addLayout(header)

        self.preview = PagePreview(panel)
        layout.addWidget(self.preview, 1)

        footer = QLabel(
            "Предпросмотр соответствует печати. Поля можно изменить справа.",
            panel,
        )
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setEnabled(False)
        layout.addWidget(footer)

        self.btn_prev.clicked.connect(lambda: self.go_page(-1))
        self.btn_next.clicked.connect(lambda: self.go_page(1))
        return panel

    def _form_layout(self):
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(7)
        return form

    def _build_right_panel(self):
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(310)

        content = QWidget(scroll)
        content.setMaximumWidth(430)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(8, 10, 10, 12)
        layout.setSpacing(10)

        self.btn_print = QPushButton("Печать…", content)
        self.btn_print.setMinimumHeight(44)
        print_font = QFont(self.btn_print.font())
        print_font.setBold(True)
        print_font.setPointSizeF(print_font.pointSizeF() + 1.0)
        self.btn_print.setFont(print_font)
        layout.addWidget(self.btn_print)

        row = QHBoxLayout()
        self.btn_preview = QPushButton("Предпросмотр", content)
        self.btn_pdf = QPushButton("В PDF…", content)
        row.addWidget(self.btn_preview)
        row.addWidget(self.btn_pdf)
        layout.addLayout(row)

        paper_group = QGroupBox("Бумага", content)
        paper_form = self._form_layout()

        self.paper_combo = QComboBox(paper_group)
        for key, label, _, _ in PAPER_SIZES:
            self.paper_combo.addItem(label, key)
        paper_form.addRow("Размер:", self.paper_combo)

        self.orientation_combo = QComboBox(paper_group)
        self.orientation_combo.addItem("Книжная", "portrait")
        self.orientation_combo.addItem("Альбомная", "landscape")
        paper_form.addRow("Ориентация листа:", self.orientation_combo)

        self.paper_type_combo = QComboBox(paper_group)
        self.paper_type_combo.addItem("Авто (по драйверу)", ("auto",))
        self.paper_type_combo.setToolTip(
            "Конкретные типы бумаги зависят от драйвера принтера."
        )
        paper_form.addRow("Тип бумаги:", self.paper_type_combo)

        self.margin_spin = QDoubleSpinBox(paper_group)
        self.margin_spin.setRange(0.0, 30.0)
        self.margin_spin.setDecimals(1)
        self.margin_spin.setSingleStep(1.0)
        self.margin_spin.setSuffix(" мм")
        self.margin_spin.setValue(5.0)
        paper_form.addRow("Поля:", self.margin_spin)

        self.spacing_spin = QDoubleSpinBox(paper_group)
        self.spacing_spin.setRange(0.0, 20.0)
        self.spacing_spin.setDecimals(1)
        self.spacing_spin.setSingleStep(1.0)
        self.spacing_spin.setSuffix(" мм")
        self.spacing_spin.setValue(2.0)
        paper_form.addRow("Интервал:", self.spacing_spin)
        paper_group.setLayout(paper_form)
        layout.addWidget(paper_group)

        layout_group = QGroupBox("Раскладка", content)
        layout_form = self._form_layout()

        self.layout_combo = QComboBox(layout_group)
        for label, _ in LAYOUT_PRESETS:
            self.layout_combo.addItem(label)
        layout_form.addRow("Фото на листе:", self.layout_combo)

        self.rows_spin = QSpinBox(layout_group)
        self.rows_spin.setRange(1, 8)
        self.rows_spin.setValue(1)
        layout_form.addRow("Рядов:", self.rows_spin)

        self.cols_spin = QSpinBox(layout_group)
        self.cols_spin.setRange(1, 8)
        self.cols_spin.setValue(1)
        layout_form.addRow("Колонок:", self.cols_spin)

        self.layout_info = QLabel(layout_group)
        self.layout_info.setWordWrap(True)
        layout_form.addRow(self.layout_info)

        self.fit_combo = QComboBox(layout_group)
        for label, value in FIT_MODES:
            self.fit_combo.addItem(label, value)
        layout_form.addRow("Заполнение:", self.fit_combo)

        self.bg_button = QPushButton("Цвет фона", layout_group)
        layout_form.addRow("Фон листа:", self.bg_button)

        self.date_check = QCheckBox("Печатать дату файла", layout_group)
        self.name_check = QCheckBox("Печатать имя файла", layout_group)
        self.cut_check = QCheckBox("Тонкие рамки вокруг фото", layout_group)
        layout_form.addRow(self.date_check)
        layout_form.addRow(self.name_check)
        layout_form.addRow(self.cut_check)
        layout_group.setLayout(layout_form)
        layout.addWidget(layout_group)

        photo_group = QGroupBox("Выбранное фото", content)
        photo_layout = QVBoxLayout(photo_group)
        self.photo_label = QLabel("Ничего не выбрано", photo_group)
        self.photo_label.setWordWrap(True)
        photo_layout.addWidget(self.photo_label)

        row = QHBoxLayout()
        self.btn_left = QPushButton("Влево 90°", photo_group)
        self.btn_right = QPushButton("Вправо 90°", photo_group)
        row.addWidget(self.btn_left)
        row.addWidget(self.btn_right)
        photo_layout.addLayout(row)

        photo_form = self._form_layout()
        self.photo_orientation = QComboBox(photo_group)
        for label, value in ORIENTATIONS:
            self.photo_orientation.addItem(label, value)
        photo_form.addRow("Ориентация фото:", self.photo_orientation)
        photo_layout.addLayout(photo_form)

        row = QHBoxLayout()
        self.btn_reset_rotation = QPushButton("Сбросить поворот", photo_group)
        self.btn_apply_all = QPushButton("Всем фото", photo_group)
        row.addWidget(self.btn_reset_rotation)
        row.addWidget(self.btn_apply_all)
        photo_layout.addLayout(row)
        layout.addWidget(photo_group)

        print_group = QGroupBox("Печать", content)
        print_form = self._form_layout()
        self.printer_combo = QComboBox(print_group)
        self.printer_combo.setToolTip(
            "Типы бумаги подгружаются из драйвера выбранного принтера."
        )
        self._populate_printer_combo()
        print_form.addRow("Принтер:", self.printer_combo)

        self.print_quality_combo = QComboBox(print_group)
        for key, label, _, _ in PRINT_QUALITIES:
            self.print_quality_combo.addItem(label, key)
        self.print_quality_combo.setToolTip(
            "Для драйверов CUPS передаётся разрешение и стандартный параметр качества."
        )
        print_form.addRow("Качество печати:", self.print_quality_combo)

        self.copies_spin = QSpinBox(print_group)
        self.copies_spin.setRange(1, 99)
        self.copies_spin.setValue(1)
        print_form.addRow("Копии:", self.copies_spin)

        self.color_combo = QComboBox(print_group)
        self.color_combo.addItem("Цветная", "color")
        self.color_combo.addItem("Чёрно-белая", "gray")
        print_form.addRow("Цветность:", self.color_combo)
        print_group.setLayout(print_form)
        layout.addWidget(print_group)

        layout.addStretch(1)
        scroll.setWidget(content)

        self.btn_print.clicked.connect(self.print_photos)
        self.btn_preview.clicked.connect(self.show_print_preview)
        self.btn_pdf.clicked.connect(self.save_pdf)

        self.paper_combo.currentIndexChanged.connect(self.on_paper_changed)
        self.orientation_combo.currentIndexChanged.connect(self.on_paper_changed)
        self.margin_spin.valueChanged.connect(self.refresh_after_setting)
        self.spacing_spin.valueChanged.connect(self.refresh_after_setting)
        self.layout_combo.currentIndexChanged.connect(self.on_layout_changed)
        self.rows_spin.valueChanged.connect(self.on_custom_grid_changed)
        self.cols_spin.valueChanged.connect(self.on_custom_grid_changed)
        self.fit_combo.currentIndexChanged.connect(self.refresh_after_setting)
        self.date_check.toggled.connect(self.refresh_after_setting)
        self.name_check.toggled.connect(self.refresh_after_setting)
        self.cut_check.toggled.connect(self.refresh_after_setting)
        self.color_combo.currentIndexChanged.connect(self.refresh_after_setting)
        self.printer_combo.currentIndexChanged.connect(self.on_printer_changed)
        self.bg_button.clicked.connect(self.choose_background)
        self.photo_orientation.currentIndexChanged.connect(self.set_selected_orientation)
        self.btn_left.clicked.connect(lambda: self.rotate_selected(-90))
        self.btn_right.clicked.connect(lambda: self.rotate_selected(90))
        self.btn_reset_rotation.clicked.connect(self.reset_selected_rotation)
        self.btn_apply_all.clicked.connect(self.apply_orientation_to_all)
        return scroll

    def _populate_printer_combo(self):
        self.printer_combo.clear()
        try:
            printers = QPrinterInfo.availablePrinters()
        except Exception:
            printers = []
        for info in printers:
            name = info.printerName()
            if name:
                self.printer_combo.addItem(name, name)
        if self.printer_combo.count() == 0:
            self.printer_combo.addItem("Принтер по умолчанию", "")
            return
        try:
            default_name = QPrinterInfo.defaultPrinter().printerName()
        except Exception:
            default_name = ""
        index = self.printer_combo.findData(default_name)
        if index >= 0:
            self.printer_combo.setCurrentIndex(index)

    @staticmethod
    def _paper_type_key(data):
        if isinstance(data, (tuple, list)) and data:
            if data[0] == "auto":
                return "auto"
            if data[0] == "generic" and len(data) > 1:
                return f"generic:{data[1]}"
            if data[0] == "ppd" and len(data) > 2:
                return f"ppd|{data[1]}|{data[2]}"
        return "auto"

    def _select_paper_type_key(self, key):
        for index in range(self.paper_type_combo.count()):
            if self._paper_type_key(self.paper_type_combo.itemData(index)) == key:
                self.paper_type_combo.setCurrentIndex(index)
                return True
        return False

    def _refresh_paper_types(self, desired_key="auto"):
        printer_name = self.printer_combo.currentData() or ""
        options = self._printer_options(printer_name) if printer_name else {}
        media = None
        for option_key, option_value in options.items():
            if option_key.startswith("mediatype"):
                media = option_value
                break
        self.paper_type_combo.blockSignals(True)
        try:
            self.paper_type_combo.clear()
            self.paper_type_combo.addItem("Авто (по драйверу)", ("auto",))
            if media:
                keyword, choices = media
                for choice in choices:
                    normalized = choice.lower().replace("_", "").replace("-", "")
                    label = PPD_CHOICE_LABELS.get(
                        normalized, choice.replace("_", " ").replace("-", " ")
                    )
                    self.paper_type_combo.addItem(label, ("ppd", keyword, choice))
            else:
                for key, label, _, _ in PAPER_TYPES[1:]:
                    self.paper_type_combo.addItem(label, ("generic", key))
        finally:
            self.paper_type_combo.blockSignals(False)
        if not self._select_paper_type_key(desired_key):
            self.paper_type_combo.setCurrentIndex(0)

    def on_printer_changed(self, *args):
        if self._loading:
            return
        key = self._paper_type_key(self.paper_type_combo.currentData())
        self._refresh_paper_types(key)

    def _printer_options(self, printer_name):
        queue = (printer_name or "").split("/", 1)[0]
        if not queue:
            return {}
        if queue in self._printer_option_cache:
            return self._printer_option_cache[queue]
        options = {}
        try:
            result = subprocess.run(
                ["lpoptions", "-p", queue, "-l"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            options = parse_lpoptions_options(result.stdout or "")
        except (OSError, subprocess.SubprocessError):
            options = {}
        self._printer_option_cache[queue] = options
        return options

    @staticmethod
    def _choose_by_synonyms(keyword, choices, synonyms):
        for synonym in synonyms:
            for choice in choices:
                normalized = choice.lower().replace("_", " ").replace("-", " ")
                if synonym in normalized:
                    return keyword, choice
        return None

    def _resolve_media_type(self, options, spec):
        synonyms = spec[3]
        for option_key, option_value in options.items():
            if not option_key.startswith("mediatype"):
                continue
            keyword, choices = option_value
            found = self._choose_by_synonyms(keyword, choices, synonyms)
            if found:
                return found
        return None

    @staticmethod
    def _find_exact_option(options, keyword, choice):
        wanted_keyword = keyword.lower()
        for option_key, option_value in options.items():
            actual_keyword, choices = option_value
            if option_key != wanted_keyword and not option_key.startswith("mediatype"):
                continue
            for actual_choice in choices:
                if actual_choice.lower() == choice.lower():
                    return actual_keyword, actual_choice
        return None

    def _resolve_quality_option(self, options, spec):
        target = spec[2]
        synonyms = spec[3]
        for option_key, option_value in options.items():
            if option_key not in {"resolution", "outputresolution", "printquality"}:
                continue
            keyword, choices = option_value
            numeric = []
            for choice in choices:
                value = choice_number(choice)
                if value is not None:
                    numeric.append((value, choice))
            if numeric:
                above = [item for item in numeric if item[0] >= target]
                if above:
                    value, choice = min(above, key=lambda item: item[0])
                else:
                    value, choice = max(numeric, key=lambda item: item[0])
                return keyword, choice
            found = self._choose_by_synonyms(keyword, choices, synonyms)
            if found:
                return found
        return None

    @staticmethod
    def _merge_cups_options(printer, options, remove_keys):
        try:
            engine = printer.printEngine()
            key = QPrintEngine.PrintEnginePropertyKey(0xfe00)
            current = engine.property(key)
            if current is None:
                flat = []
            elif isinstance(current, str):
                flat = [current]
            else:
                flat = [str(value) for value in current]
            remove = {str(value).lower() for value in remove_keys}
            remove.update(str(value).lower() for value in options)
            pairs = []
            for index in range(0, len(flat) - 1, 2):
                if flat[index].lower() not in remove:
                    pairs.append(flat[index])
                    pairs.append(flat[index + 1])
            for option, value in options.items():
                pairs.append(str(option))
                pairs.append(str(value))
            engine.setProperty(key, pairs)
        except Exception:
            return

    def _quality_spec(self):
        key = self.print_quality_combo.currentData() or "auto"
        for spec in PRINT_QUALITIES:
            if spec[0] == key:
                return spec
        return PRINT_QUALITIES[0]

    def apply_print_options(self, printer):
        if printer.outputFormat() != QPrinter.OutputFormat.NativeFormat:
            return
        if self.is_grayscale():
            printer.setColorMode(QPrinter.ColorMode.GrayScale)
        else:
            printer.setColorMode(QPrinter.ColorMode.Color)
        paper_data = self.paper_type_combo.currentData()
        quality = self._quality_spec()
        paper_auto = not isinstance(paper_data, (tuple, list)) or paper_data[0] == "auto"
        if paper_auto and quality[0] == "auto":
            return
        printer_name = printer.printerName()
        options = {}
        remove = set()
        if quality[0] != "auto":
            if quality[2]:
                printer.setResolution(quality[2])
            options["print-quality"] = {"high": "5", "medium": "4", "economy": "3"}[quality[0]]
            remove.update({"print-quality", "resolution", "outputresolution", "printquality"})
            if printer_name:
                ppd = self._printer_options(printer_name)
                found = self._resolve_quality_option(ppd, quality)
                if found:
                    options[found[0]] = found[1]
                    remove.add(found[0].lower())
        if not paper_auto:
            if paper_data[0] == "ppd":
                keyword = paper_data[1]
                choice = paper_data[2]
                if printer_name:
                    ppd = self._printer_options(printer_name)
                    found = self._find_exact_option(ppd, keyword, choice)
                    if found:
                        keyword, choice = found
                    elif ppd:
                        keyword = None
                if keyword:
                    options[keyword] = choice
                    remove.update({"media-type", "mediatype"})
            elif paper_data[0] == "generic":
                spec = None
                for candidate in PAPER_TYPES:
                    if candidate[0] == paper_data[1]:
                        spec = candidate
                        break
                if spec is not None:
                    found = None
                    if printer_name:
                        ppd = self._printer_options(printer_name)
                        found = self._resolve_media_type(ppd, spec)
                    if found:
                        options[found[0]] = found[1]
                    else:
                        options["media-type"] = spec[2]
                    remove.update({"media-type", "mediatype"})
        if printer_name and options:
            self._merge_cups_options(printer, options, remove)

    def _load_settings(self):
        geometry = self.settings.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        sizes = self.settings.value("splitter")
        if isinstance(sizes, list) and len(sizes) == 3:
            self.splitter.setSizes([max(1, int(value)) for value in sizes])

        last_dir = self.settings.value("last_dir")
        if isinstance(last_dir, str) and os.path.isdir(last_dir):
            self._last_dir = last_dir

        paper = self.settings.value("paper", "A4")
        index = self.paper_combo.findData(paper)
        if index >= 0:
            self.paper_combo.setCurrentIndex(index)

        orientation = self.settings.value("orientation", "portrait")
        index = self.orientation_combo.findData(orientation)
        if index >= 0:
            self.orientation_combo.setCurrentIndex(index)

        self._pending_paper_type = str(self.settings.value("paper_type", "auto"))
        if self._pending_paper_type in {spec[0] for spec in PAPER_TYPES[1:]}:
            self._pending_paper_type = "generic:" + self._pending_paper_type

        saved_printer = self.settings.value("printer", "")
        index = self.printer_combo.findData(saved_printer)
        if index >= 0:
            self.printer_combo.setCurrentIndex(index)

        print_quality = self.settings.value("print_quality", "auto")
        index = self.print_quality_combo.findData(print_quality)
        if index >= 0:
            self.print_quality_combo.setCurrentIndex(index)

        layout_index = self._as_int(self.settings.value("layout", 0), 0)
        layout_index = max(0, min(layout_index, len(LAYOUT_PRESETS) - 1))
        self.layout_combo.setCurrentIndex(layout_index)

        self.rows_spin.setValue(max(1, self._as_int(self.settings.value("rows", 1), 1)))
        self.cols_spin.setValue(max(1, self._as_int(self.settings.value("cols", 1), 1)))

        fit = self.settings.value("fit", "cover")
        index = self.fit_combo.findData(fit)
        if index >= 0:
            self.fit_combo.setCurrentIndex(index)

        self.margin_spin.setValue(
            self._as_float(self.settings.value("margin", 5.0), 5.0)
        )
        self.spacing_spin.setValue(
            self._as_float(self.settings.value("spacing", 2.0), 2.0)
        )

        color = QColor(self.settings.value("background", "#ffffff"))
        if color.isValid():
            self.page_bg = color
        self._update_bg_button()

        self.date_check.setChecked(
            self._as_bool(self.settings.value("print_date", False))
        )
        self.name_check.setChecked(
            self._as_bool(self.settings.value("print_name", False))
        )
        self.cut_check.setChecked(
            self._as_bool(self.settings.value("cut_lines", False))
        )

        self.copies_spin.setValue(
            max(1, self._as_int(self.settings.value("copies", 1), 1))
        )
        color_mode = self.settings.value("color_mode", "color")
        index = self.color_combo.findData(color_mode)
        if index >= 0:
            self.color_combo.setCurrentIndex(index)

    def _save_settings(self):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("splitter", self.splitter.sizes())
        self.settings.setValue("last_dir", self._last_dir)
        self.settings.setValue("paper", self.paper_combo.currentData())
        self.settings.setValue("orientation", self.orientation_combo.currentData())
        self.settings.setValue("printer", self.printer_combo.currentData())
        self.settings.setValue("paper_type", self._paper_type_key(self.paper_type_combo.currentData()))
        self.settings.setValue("print_quality", self.print_quality_combo.currentData())
        self.settings.setValue("layout", self.layout_combo.currentIndex())
        self.settings.setValue("rows", self.rows_spin.value())
        self.settings.setValue("cols", self.cols_spin.value())
        self.settings.setValue("fit", self.fit_combo.currentData())
        self.settings.setValue("margin", self.margin_spin.value())
        self.settings.setValue("spacing", self.spacing_spin.value())
        self.settings.setValue("background", self.page_bg.name())
        self.settings.setValue("print_date", self.date_check.isChecked())
        self.settings.setValue("print_name", self.name_check.isChecked())
        self.settings.setValue("cut_lines", self.cut_check.isChecked())
        self.settings.setValue("copies", self.copies_spin.value())
        self.settings.setValue("color_mode", self.color_combo.currentData())
        self.settings.sync()

    @staticmethod
    def _as_int(value, default):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _as_float(value, default):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _as_bool(value):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() in {"1", "true", "yes", "on"}
        return bool(value)

    def current_paper_key(self):
        return self.paper_combo.currentData() or "A4"

    def current_orientation(self):
        if self.orientation_combo.currentData() == "landscape":
            return QPageLayout.Orientation.Landscape
        return QPageLayout.Orientation.Portrait

    def current_page_size(self):
        return page_size_for_key(self.current_paper_key())

    def paper_size_points(self):
        size = self.current_page_size().size(QPageSize.Unit.Point)
        if self.current_orientation() == QPageLayout.Orientation.Landscape:
            return QSizeF(size.height(), size.width())
        return size

    def is_grayscale(self):
        return self.color_combo.currentData() == "gray"

    def _preset_grid(self, orientation=None):
        cells = LAYOUT_PRESETS[self.layout_combo.currentIndex()][1]
        if orientation is None:
            orientation = self.current_orientation()
        portrait = orientation == QPageLayout.Orientation.Portrait
        if cells == 1:
            return 1, 1
        if cells == 2:
            return (2, 1) if portrait else (1, 2)
        if cells == 4:
            return 2, 2
        if cells == 6:
            return (3, 2) if portrait else (2, 3)
        if cells == 9:
            return 3, 3
        if cells == 16:
            return 4, 4
        return max(1, self.rows_spin.value()), max(1, self.cols_spin.value())

    def grid_dimensions(self, orientation=None):
        if self.layout_combo.currentIndex() == len(LAYOUT_PRESETS) - 1:
            return max(1, self.rows_spin.value()), max(1, self.cols_spin.value())
        return self._preset_grid(orientation)

    def per_page(self):
        rows, cols = self.grid_dimensions()
        return max(1, rows * cols)

    def _sync_grid_controls(self):
        custom = self.layout_combo.currentIndex() == len(LAYOUT_PRESETS) - 1
        rows, cols = self.grid_dimensions()
        self.rows_spin.blockSignals(True)
        self.cols_spin.blockSignals(True)
        if not custom:
            self.rows_spin.setValue(rows)
            self.cols_spin.setValue(cols)
        self.rows_spin.blockSignals(False)
        self.cols_spin.blockSignals(False)
        self.rows_spin.setEnabled(custom)
        self.cols_spin.setEnabled(custom)
        cells = rows * cols
        if cells == 1:
            part = "весь лист"
        else:
            part = f"1/{cells} листа"
        self.layout_info.setText(f"На листе: {cells} фото · {part}")

    def on_paper_changed(self, *args):
        if self._loading:
            return
        self._sync_grid_controls()
        self._refresh_preview()

    def on_layout_changed(self, *args):
        if self._loading:
            return
        self._sync_grid_controls()
        self._refresh_preview()

    def on_custom_grid_changed(self, *args):
        if self._loading:
            return
        if self.layout_combo.currentIndex() != len(LAYOUT_PRESETS) - 1:
            return
        self._sync_grid_controls()
        self._refresh_preview()

    def refresh_after_setting(self, *args):
        if self._loading:
            return
        self._refresh_preview()

    def all_photos(self):
        return [
            self.photo_list.item(index).data(Qt.ItemDataRole.UserRole)
            for index in range(self.photo_list.count())
        ]

    def has_photos(self):
        return self.photo_list.count() > 0

    def selected_photos(self):
        return [
            item.data(Qt.ItemDataRole.UserRole)
            for item in self.photo_list.selectedItems()
        ]

    def page_count(self):
        count = self.photo_list.count()
        if count == 0:
            return 1
        return max(1, math.ceil(count / self.per_page()))

    def _refresh_preview(self):
        total = self.page_count()
        if self.current_page >= total:
            self.current_page = total - 1
        if self.current_page < 0:
            self.current_page = 0
        self.preview.set_page(self.paper_size_points(), self.current_page, self)
        if self.has_photos():
            self.page_label.setText(
                f"Страница {self.current_page + 1} из {total}"
            )
        else:
            self.page_label.setText("Нет фотографий")
        self.btn_prev.setEnabled(self.current_page > 0)
        self.btn_next.setEnabled(self.current_page < total - 1)
        has_photos = self.has_photos()
        for button in (self.btn_print, self.btn_preview, self.btn_pdf):
            button.setEnabled(has_photos)
        if has_photos:
            self.statusBar().showMessage(
                f"Фотографий: {self.photo_list.count()} · "
                f"Страниц: {total} · "
                f"На лист: {self.grid_dimensions()[0]}×{self.grid_dimensions()[1]}"
            )
        else:
            self.statusBar().showMessage("Добавьте фотографии")

    def go_page(self, delta):
        total = self.page_count()
        target = max(0, min(total - 1, self.current_page + delta))
        if target != self.current_page:
            self.current_page = target
            self._refresh_preview()

    def paint_page(self, painter, page_rect, page_index, print_mode, orientation=None):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setClipRect(page_rect)
        painter.fillRect(page_rect, self.page_bg)

        rows, cols = self.grid_dimensions(orientation)
        cells_per_page = max(1, rows * cols)
        margin = self.margin_spin.value() * MM_TO_PT
        gap = self.spacing_spin.value() * MM_TO_PT
        inner_w = max(1.0, page_rect.width() - 2.0 * margin - (cols - 1) * gap)
        inner_h = max(1.0, page_rect.height() - 2.0 * margin - (rows - 1) * gap)
        cell_w = inner_w / cols
        cell_h = inner_h / rows
        photos = self.all_photos()
        fit_mode = self.fit_combo.currentData() or "cover"
        draw_captions = self.date_check.isChecked() or self.name_check.isChecked()

        for row in range(rows):
            for col in range(cols):
                index = page_index * cells_per_page + row * cols + col
                x = page_rect.left() + margin + col * (cell_w + gap)
                y = page_rect.top() + margin + row * (cell_h + gap)
                cell = QRectF(x, y, cell_w, cell_h)
                if index >= len(photos):
                    if not print_mode:
                        painter.setBrush(Qt.BrushStyle.NoBrush)
                        painter.setPen(
                            QPen(QColor(210, 210, 210), 0.6, Qt.PenStyle.DashLine)
                        )
                        painter.drawRect(cell.adjusted(2, 2, -2, -2))
                    continue

                photo = photos[index]
                if print_mode:
                    image = self.load_image(photo, None, None, True)
                else:
                    image = self.preview_image(photo)
                if image.isNull():
                    if not print_mode:
                        painter.setPen(QColor(180, 90, 90))
                        painter.drawText(
                            cell,
                            Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                            "Не удалось открыть",
                        )
                    continue

                self.draw_photo(painter, image, cell, fit_mode)
                if self.cut_check.isChecked():
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.setPen(QPen(QColor(155, 155, 155), 0.3))
                    painter.drawRect(cell)
                if draw_captions:
                    self.draw_captions(painter, cell, photo)

        painter.restore()

    @staticmethod
    def draw_photo(painter, image, target, mode):
        painter.save()
        painter.setClipRect(target)
        if mode == "stretch":
            painter.drawImage(target, image)
        elif mode == "contain":
            image_rect = fit_rect(image.size(), target)
            painter.drawImage(image_rect, image)
        else:
            image_ratio = image.width() / max(1.0, float(image.height()))
            cell_ratio = target.width() / max(1.0, float(target.height()))
            if image_ratio > cell_ratio:
                source_w = image.height() * cell_ratio
                source = QRectF(
                    (image.width() - source_w) / 2.0,
                    0,
                    source_w,
                    image.height(),
                )
            else:
                source_h = image.width() / cell_ratio
                source = QRectF(
                    0,
                    (image.height() - source_h) / 2.0,
                    image.width(),
                    source_h,
                )
            painter.drawImage(target, image, source)
        painter.restore()

    def draw_captions(self, painter, cell, photo):
        if cell.width() < 55 or cell.height() < 38:
            return
        parts = []
        if self.date_check.isChecked():
            try:
                parts.append(
                    datetime.fromtimestamp(os.path.getmtime(photo.path)).strftime(
                        "%d.%m.%Y"
                    )
                )
            except OSError:
                pass
        if self.name_check.isChecked():
            parts.append(Path(photo.path).stem)
        if not parts:
            return
        text = " · ".join(parts)
        font = QFont(self.font())
        font.setPixelSize(int(max(6.0, min(10.0, cell.height() * 0.03))))
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        max_width = max(1.0, cell.width() - 4.0 * MM_TO_PT)
        text = metrics.elidedText(
            text, Qt.TextElideMode.ElideRight, int(max_width)
        )
        text_width = min(max_width, metrics.horizontalAdvance(text))
        height = metrics.height()
        padding = 1.2 * MM_TO_PT
        badge = QRectF(
            cell.left() + 1.5 * MM_TO_PT,
            cell.bottom() - height - 2.2 * MM_TO_PT,
            text_width + 2.0 * padding,
            height + 1.0 * padding,
        )
        painter.save()
        painter.setClipRect(cell)
        painter.fillRect(badge, QColor(0, 0, 0, 135))
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(
            badge.adjusted(padding, 0, -padding, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            text,
        )
        painter.restore()

    def load_image(
        self, photo, max_side=None, grayscale=None, force_orientation=True
    ):
        reader = QImageReader(photo.path)
        reader.setAutoTransform(True)
        if max_side:
            source_size = reader.size()
            if (
                source_size.isValid()
                and max(source_size.width(), source_size.height()) > max_side
            ):
                reader.setScaledSize(
                    source_size.scaled(
                        max_side,
                        max_side,
                        Qt.AspectRatioMode.KeepAspectRatio,
                    )
                )
        image = reader.read()
        if image.isNull():
            return image

        angle = photo.rotation % 360
        if force_orientation:
            if photo.orientation == "portrait" and image.width() > image.height():
                angle = (angle + 90) % 360
            elif photo.orientation == "landscape" and image.height() > image.width():
                angle = (angle + 90) % 360
        if angle:
            image = image.transformed(QTransform().rotate(angle))
        if max_side and max(image.width(), image.height()) > max_side:
            image = image.scaled(
                max_side,
                max_side,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        if grayscale is None:
            grayscale = self.is_grayscale()
        if grayscale:
            image = image.convertToFormat(QImage.Format.Format_Grayscale8)
        return image

    def preview_image(self, photo):
        max_side = 1400
        key = (
            photo.path,
            photo.rotation,
            photo.orientation,
            max_side,
            self.is_grayscale(),
        )
        if key in self._image_cache:
            self._image_cache.move_to_end(key)
            return self._image_cache[key]
        image = self.load_image(photo, max_side, None, True)
        if not image.isNull():
            self._image_cache[key] = image
            while len(self._image_cache) > 28:
                self._image_cache.popitem(last=False)
        return image

    def _refresh_item_icon(self, item, photo):
        image = self.load_image(photo, 180, False, True)
        if not image.isNull():
            pixmap = QPixmap.fromImage(image).scaled(
                QSize(92, 68),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            item.setIcon(QIcon(pixmap))
        else:
            item.setIcon(
                self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
            )
        orientation_label = dict(ORIENTATIONS).get(photo.orientation, "Как есть")
        item.setToolTip(
            f"{photo.path}\nПоворот: {photo.rotation}°\nОриентация: {orientation_label}"
        )

    def add_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Добавить фотографии",
            self._last_dir,
            IMAGE_FILTER,
        )
        if files:
            self._last_dir = os.path.dirname(files[0])
            self.add_paths(files)

    def add_folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "Добавить папку с фотографиями",
            self._last_dir,
        )
        if not folder:
            return
        self._last_dir = folder
        paths = []
        for root, _, names in os.walk(folder):
            for name in names:
                path = os.path.join(root, name)
                if Path(name).suffix.lower() in FOLDER_EXTENSIONS:
                    paths.append(path)
        paths.sort(key=lambda value: value.lower())
        if not paths:
            QMessageBox.information(
                self,
                APP_NAME,
                "В выбранной папке не найдено поддерживаемых изображений.",
            )
            return
        self.add_paths(paths)

    def add_paths(self, paths):
        if not paths:
            return
        self._loading = True
        added_items = []
        failed = []
        first_new_index = self.photo_list.count()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for path in paths:
                reader = QImageReader(path)
                reader.setAutoTransform(True)
                if not reader.canRead():
                    failed.append(path)
                    continue
                photo = Photo(path=os.path.abspath(path))
                item = QListWidgetItem(Path(path).name)
                item.setData(Qt.ItemDataRole.UserRole, photo)
                item.setSizeHint(QSize(0, 74))
                self._refresh_item_icon(item, photo)
                self.photo_list.addItem(item)
                added_items.append(item)
        finally:
            QApplication.restoreOverrideCursor()
            self._loading = False

        if added_items:
            self.photo_list.clearSelection()
            self.photo_list.setCurrentItem(added_items[0])
            added_items[0].setSelected(True)
            self.photo_list.scrollToItem(added_items[0])
            self.current_page = min(
                self.page_count() - 1, first_new_index // self.per_page()
            )
        self._refresh_preview()
        self.update_photo_controls()
        if failed:
            names = "\n".join(Path(path).name for path in failed[:8])
            if len(failed) > 8:
                names += f"\n… и ещё {len(failed) - 8}"
            QMessageBox.warning(
                self,
                APP_NAME,
                "Не удалось открыть файлы:\n\n" + names,
            )

    def remove_selected(self):
        items = self.photo_list.selectedItems()
        if not items:
            return
        for item in items:
            row = self.photo_list.row(item)
            if row >= 0:
                self.photo_list.takeItem(row)
        self._refresh_preview()
        self.update_photo_controls()

    def clear_photos(self):
        if self.photo_list.count() == 0:
            return
        answer = QMessageBox.question(
            self,
            APP_NAME,
            "Удалить все фотографии из списка?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.photo_list.clear()
        self.current_page = 0
        self._refresh_preview()
        self.update_photo_controls()

    def move_selected(self, delta):
        item = self.photo_list.currentItem()
        if item is None:
            return
        row = self.photo_list.row(item)
        target = row + delta
        if target < 0 or target >= self.photo_list.count():
            return
        item = self.photo_list.takeItem(row)
        self.photo_list.insertItem(target, item)
        self.photo_list.setCurrentItem(item)
        item.setSelected(True)
        self.current_page = min(
            self.page_count() - 1, target // self.per_page()
        )
        self._refresh_preview()

    def on_order_changed(self, *args):
        if self._loading:
            return
        self._refresh_preview()

    def show_list_menu(self, position):
        menu = QMenu(self)
        menu.addAction(self.act_rotate_left)
        menu.addAction(self.act_rotate_right)
        menu.addAction(self.act_reset_rotation)
        menu.addSeparator()
        menu.addAction(self.act_up)
        menu.addAction(self.act_down)
        menu.addSeparator()
        menu.addAction(self.act_remove)
        menu.exec(self.photo_list.viewport().mapToGlobal(position))

    def update_photo_controls(self):
        photos = self.selected_photos()
        enabled = bool(photos)
        for widget in (
            self.btn_left,
            self.btn_right,
            self.btn_reset_rotation,
            self.photo_orientation,
            self.btn_apply_all,
        ):
            widget.setEnabled(enabled)
        if not photos:
            self.photo_label.setText("Ничего не выбрано")
        elif len(photos) == 1:
            self.photo_label.setText(Path(photos[0].path).name)
        else:
            self.photo_label.setText(f"Выбрано фотографий: {len(photos)}")
        if photos:
            index = self.photo_orientation.findData(photos[0].orientation)
            self.photo_orientation.blockSignals(True)
            self.photo_orientation.setCurrentIndex(max(0, index))
            self.photo_orientation.blockSignals(False)
        self.btn_up.setEnabled(enabled)
        self.btn_down.setEnabled(enabled)
        self.btn_remove.setEnabled(enabled)

    def rotate_selected(self, delta):
        photos = self.selected_photos()
        if not photos:
            return
        for photo in photos:
            photo.rotation = (photo.rotation + delta) % 360
        for item in self.photo_list.selectedItems():
            self._refresh_item_icon(item, item.data(Qt.ItemDataRole.UserRole))
        self._refresh_preview()

    def reset_selected_rotation(self):
        photos = self.selected_photos()
        if not photos:
            return
        for photo in photos:
            photo.rotation = 0
        for item in self.photo_list.selectedItems():
            self._refresh_item_icon(item, item.data(Qt.ItemDataRole.UserRole))
        self._refresh_preview()

    def set_selected_orientation(self, *args):
        if self._loading:
            return
        photos = self.selected_photos()
        if not photos:
            return
        value = self.photo_orientation.currentData() or "auto"
        for photo in photos:
            photo.orientation = value
        for item in self.photo_list.selectedItems():
            self._refresh_item_icon(item, item.data(Qt.ItemDataRole.UserRole))
        self._refresh_preview()

    def apply_orientation_to_all(self):
        value = self.photo_orientation.currentData() or "auto"
        self._loading = True
        try:
            for index in range(self.photo_list.count()):
                item = self.photo_list.item(index)
                photo = item.data(Qt.ItemDataRole.UserRole)
                photo.orientation = value
                self._refresh_item_icon(item, photo)
        finally:
            self._loading = False
        self._refresh_preview()

    def choose_background(self):
        color = QColorDialog.getColor(self.page_bg, self, "Цвет фона листа")
        if color.isValid():
            self.page_bg = color
            self._update_bg_button()
            self._refresh_preview()

    def _update_bg_button(self):
        pixmap = QPixmap(20, 20)
        pixmap.fill(self.page_bg)
        self.bg_button.setIcon(QIcon(pixmap))
        self.bg_button.setText(self.page_bg.name().upper())

    def make_printer(self):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer_name = self.printer_combo.currentData()
        if printer_name:
            printer.setPrinterName(printer_name)
        printer.setPageSize(self.current_page_size())
        printer.setPageOrientation(self.current_orientation())
        printer.setCopyCount(max(1, self.copies_spin.value()))
        if self.is_grayscale():
            printer.setColorMode(QPrinter.ColorMode.GrayScale)
        else:
            printer.setColorMode(QPrinter.ColorMode.Color)
        quality_dpi = self._quality_spec()[2]
        printer.setResolution(quality_dpi or 600)
        printer.setDocName("Фотопечать")
        printer.setCreator(APP_NAME)
        printer.setFullPage(True)
        return printer

    def _render_document(self, printer):
        if not self.has_photos():
            return
        printer.setFullPage(True)
        painter = QPainter()
        if not painter.begin(printer):
            raise RuntimeError("Не удалось начать печать.")
        try:
            page_rect = printer.pageRect(QPrinter.Unit.Point)
            if page_rect.width() <= 0 or page_rect.height() <= 0:
                page_rect = printer.paperRect(QPrinter.Unit.Point)
            viewport = painter.viewport()
            painter.scale(
                viewport.width() / max(1.0, page_rect.width()),
                viewport.height() / max(1.0, page_rect.height()),
            )

            total = self.page_count()
            pages = list(range(total))
            try:
                print_range = printer.printRange()
                if print_range == QPrinter.PrintRange.PageRange:
                    first = max(1, printer.fromPage())
                    last = min(total, printer.toPage())
                    if first <= last:
                        pages = list(range(first - 1, last))
                elif print_range == QPrinter.PrintRange.CurrentPage:
                    pages = [min(self.current_page, total - 1)]
            except Exception:
                pages = list(range(total))

            for number, page_index in enumerate(pages):
                if number:
                    printer.newPage()
                self.paint_page(
                    painter,
                    QRectF(0, 0, page_rect.width(), page_rect.height()),
                    page_index,
                    True,
                    printer.pageLayout().orientation(),
                )
        finally:
            painter.end()

    def print_photos(self):
        if not self.has_photos():
            return
        printer = self.make_printer()
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle("Печать фотографий")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.apply_print_options(printer)
            self._render_document(printer)
            self.statusBar().showMessage("Задание отправлено на печать", 5000)
        except Exception as error:
            QMessageBox.critical(
                self,
                APP_NAME,
                f"Не удалось напечатать фотографии:\n\n{error}",
            )
        finally:
            QApplication.restoreOverrideCursor()

    def show_print_preview(self):
        if not self.has_photos():
            return
        printer = self.make_printer()
        dialog = QPrintPreviewDialog(printer, self)
        dialog.setWindowTitle("Предпросмотр печати")
        dialog.resize(1200, 900)
        dialog.paintRequested.connect(self.render_print_preview)
        dialog.exec()

    def render_print_preview(self, printer):
        try:
            self.apply_print_options(printer)
            self._render_document(printer)
        except Exception as error:
            QMessageBox.critical(
                self,
                APP_NAME,
                f"Не удалось построить предпросмотр:\n\n{error}",
            )

    def save_pdf(self):
        if not self.has_photos():
            return
        default_name = os.path.join(self._last_dir, "Фотографии.pdf")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить в PDF",
            default_name,
            "PDF (*.pdf)",
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        self._last_dir = os.path.dirname(path)

        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(path)
        printer.setPageSize(self.current_page_size())
        printer.setPageOrientation(self.current_orientation())
        printer.setResolution(300)
        printer.setFullPage(True)
        printer.setDocName("Фотопечать")
        printer.setCreator(APP_NAME)
        if self.is_grayscale():
            printer.setColorMode(QPrinter.ColorMode.GrayScale)
        else:
            printer.setColorMode(QPrinter.ColorMode.Color)

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._render_document(printer)
            self.statusBar().showMessage(f"PDF сохранён: {path}", 6000)
            QMessageBox.information(
                self,
                APP_NAME,
                f"Файл сохранён:\n{path}",
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                APP_NAME,
                f"Не удалось сохранить PDF:\n\n{error}",
            )
        finally:
            QApplication.restoreOverrideCursor()

    def show_about(self):
        QMessageBox.about(
            self,
            "О программе",
            f"<b>{APP_NAME} {APP_VERSION}</b><br><br>"
            "Печать фотографий с предпросмотром каждой страницы, "
            "выбором раскладки, ориентации, полей и обрезки.<br><br>"
            "Работает через CUPS и Qt Print Support. "
            "Все операции выполняются локально.",
        )

    def closeEvent(self, event):
        if not self._skip_save:
            self._save_settings()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("PhotoPrint")
    app.setDesktopFileName(APP_ID)
    icon_path = Path(__file__).resolve().with_name("photoprint.svg")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    if "--check" in sys.argv:
        window = MainWindow()
        window._skip_save = True
        window.close()
        print("OK")
        return 0

    paths = [path for path in sys.argv[1:] if os.path.isfile(path)]
    window = MainWindow(paths)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
