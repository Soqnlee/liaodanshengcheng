from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from queue import Queue, Empty
import sys

from PySide6.QtCore import QSettings, QTimer, Qt, QBuffer, QIODevice, QSize, QStandardPaths
from PySide6.QtGui import QAction, QColor, QFont, QFontDatabase, QIcon
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (QApplication, QAbstractItemView, QCheckBox, QComboBox,
    QDialog, QFileDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QProgressBar,
    QStackedWidget, QTabWidget, QTableWidget, QTableWidgetItem, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget)

from .model import Dataset, Source, DataConflictError, combine, discover, fmt, materials, orders, parse_file, rooms
from .report import ReportOptions, export_csv, export_pdfs, pdf_bytes, source_output_folders
from .desktop import open_in_edge


BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
ASSETS = BASE_DIR / "assets"

STYLE = """
/* ---------- 全局 ---------- */
QWidget { color: #1e293b; font-family: 'Noto Sans SC', 'Microsoft YaHei UI'; font-size: 15px; }
QMainWindow, QWidget#root, QDialog { background: #eef2f7; }

/* ---------- 卡片 ---------- */
QFrame#card { background: white; border: 1px solid #e2e8f0; border-radius: 14px; }

/* ---------- 标题与文字 ---------- */
QLabel#brand { font-size: 21px; font-weight: 700; color: #0f172a; }
QLabel#subtitle { color: #64748b; font-size: 13px; }
QLabel#step { font-size: 17px; font-weight: 600; color: #0f172a; }
QLabel#stepBadge { background: #eaf1ff; color: #2563eb; font-size: 15px; font-weight: 700; border-radius: 14px; }
QLabel#caption { color: #475569; font-size: 13px; font-weight: 600; }
QLabel#muted { color: #64748b; font-size: 13px; }
QLabel#hint { color: #94a3b8; font-size: 13px; }
QLabel#selection { color: #2563eb; font-size: 14px; font-weight: 600; }
QLabel#source { color: #475569; font-size: 13px; }
QLabel#empty { color: #64748b; font-size: 18px; font-weight: 600; }
QLabel#emptyHint { color: #94a3b8; font-size: 13px; }

/* ---------- 提示条 ---------- */
QLabel#notice { background: #fff7ed; color: #9a3412; padding: 10px 14px; border-radius: 10px; border: 1px solid #fed7aa; }
QLabel#success { background: #ecfdf3; color: #15803d; padding: 10px 14px; border-radius: 10px; border: 1px solid #bbf7d0; }

/* ---------- 按钮 ---------- */
QPushButton { background: white; border: 1px solid #cbd5e1; border-radius: 8px; padding: 9px 18px; min-height: 24px; color: #1e293b; }
QPushButton:hover { background: #f1f5f9; border-color: #94a3b8; }
QPushButton:pressed { background: #e2e8f0; }
QPushButton:focus { border: 2px solid #2563eb; padding: 8px 17px; }
QPushButton:disabled { color: #94a3b8; background: #f1f5f9; border-color: #e2e8f0; }
QPushButton#primary, QPushButton#simpleGenerate { background: #1d4ed8; color: white; border-color: #1d4ed8; font-weight: 600; }
QPushButton#primary:hover, QPushButton#simpleGenerate:hover { background: #1e40af; border-color: #1e40af; }
QPushButton#primary:pressed, QPushButton#simpleGenerate:pressed { background: #172554; border-color: #172554; }
QPushButton#primary:disabled, QPushButton#simpleGenerate:disabled { background: #c3d2f2; border-color: #c3d2f2; color: white; }
QPushButton#primary:focus, QPushButton#simpleGenerate:focus { border: 2px solid #93c5fd; padding: 8px 17px; }
QPushButton#simpleGenerate { font-size: 16px; }
QPushButton#generate { background: white; color: #334155; border-color: #cbd5e1; font-weight: 600; font-size: 16px; }
QPushButton#generate:hover { background: #f8fafc; border-color: #94a3b8; }
QPushButton#generate:pressed { background: #e2e8f0; border-color: #94a3b8; }
QPushButton#generate:disabled { color: #94a3b8; background: #f1f5f9; border-color: #e2e8f0; }
QPushButton#generate:focus { border: 2px solid #94a3b8; padding: 8px 17px; }
QPushButton#settings { font-size: 14px; padding: 7px 14px; }
QPushButton#bannerBtn { padding: 6px 12px; font-size: 13px; min-height: 20px; }
QPushButton#preview { min-width: 104px; }

/* ---------- 输入控件 ---------- */
QLineEdit, QComboBox { background: white; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px 12px; selection-background-color: #bfdbfe; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #2563eb; }
QLineEdit:read-only { background: #f8fafc; color: #64748b; }
QComboBox::drop-down { width: 30px; border: none; }
QComboBox::down-arrow { image: url("$ARROW_ICON"); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background: white; border: 1px solid #e2e8f0; border-radius: 8px; padding: 4px; selection-background-color: #eaf1ff; selection-color: #1e293b; outline: none; }
QComboBox QAbstractItemView::item { min-height: 28px; padding: 2px 8px; border-radius: 6px; }

/* ---------- 列表与表格 ---------- */
QTreeWidget, QTableWidget { background: white; alternate-background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px; outline: none; }
QTableWidget { gridline-color: #e2e8f0; }
QTreeWidget::item { padding: 9px 8px; border: none; }
QTreeWidget::item:hover { background: #f1f6ff; }
QTreeWidget::item:selected, QTableWidget::item:selected { background: #eaf1ff; color: #1e293b; }
QTreeWidget::indicator, QCheckBox::indicator { width: 20px; height: 20px; }
QTreeWidget::indicator:unchecked, QCheckBox::indicator:unchecked { background: white; border: 2px solid #94a3b8; border-radius: 5px; }
QTreeWidget::indicator:unchecked:hover, QCheckBox::indicator:unchecked:hover { border-color: #2563eb; }
QTreeWidget::indicator:checked, QCheckBox::indicator:checked { background: #2563eb; border: 2px solid #2563eb; border-radius: 5px; image: url("$CHECK_ICON"); }
QCheckBox::indicator:indeterminate { background: #2563eb; border: 2px solid #2563eb; border-radius: 5px; image: url("$PARTIAL_ICON"); }
QHeaderView::section { background: #f8fafc; border: none; border-bottom: 1px solid #e2e8f0; padding: 10px 12px; color: #64748b; font-weight: 600; }
QHeaderView::section:first { border-top-left-radius: 10px; }
QHeaderView::section:last { border-top-right-radius: 10px; }
QCheckBox { spacing: 8px; }
QCheckBox:disabled { color: #94a3b8; }
QCheckBox::indicator:disabled { background: #f1f5f9; border-color: #cbd5e1; }

/* ---------- 选项卡 ---------- */
QTabWidget::pane { background: white; border: 1px solid #e2e8f0; border-radius: 12px; top: 6px; }
QTabBar { qproperty-drawBase: 0; }
QTabBar::tab { padding: 8px 18px; color: #64748b; border-radius: 8px; margin: 2px 2px 8px 2px; }
QTabBar::tab:hover { color: #1e293b; background: #f1f5f9; }
QTabBar::tab:selected { background: #eaf1ff; color: #1d4ed8; font-weight: 600; }

/* ---------- 状态栏与进度条 ---------- */
QStatusBar { background: #eef2f7; color: #64748b; font-size: 13px; border-top: 1px solid #e2e8f0; }
QStatusBar::item { border: none; }
QProgressBar { background: #e2e8f0; border: none; border-radius: 4px; }
QProgressBar::chunk { background: #2563eb; border-radius: 4px; }

/* ---------- 滚动条 ---------- */
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: #cbd5e1; border-radius: 5px; min-height: 32px; }
QScrollBar::handle:vertical:hover { background: #94a3b8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px 4px; }
QScrollBar::handle:horizontal { background: #cbd5e1; border-radius: 5px; min-width: 32px; }
QScrollBar::handle:horizontal:hover { background: #94a3b8; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* ---------- 其他 ---------- */
QToolTip { background: #0f172a; color: white; border: none; padding: 6px 10px; border-radius: 6px; font-size: 13px; }
QMessageBox QPushButton { min-width: 88px; }
"""


def label(text, name=None):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        w.setObjectName(name)
    return w


def button(text, callback, primary=False):
    w = QPushButton(text)
    w.setAccessibleName(text)
    if primary:
        w.setObjectName("primary")
    w.clicked.connect(callback)
    return w


def step_badge(number):
    """步骤编号：圆形浅蓝底、蓝色数字。"""
    w = QLabel(str(number))
    w.setObjectName("stepBadge")
    w.setFixedSize(28, 28)
    w.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return w


def card():
    frame = QFrame()
    frame.setObjectName("card")
    shadow = QGraphicsDropShadowEffect(frame)
    shadow.setBlurRadius(28)
    shadow.setOffset(0, 3)
    shadow.setColor(QColor(15, 23, 42, 16))
    frame.setGraphicsEffect(shadow)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 16, 20, 16)
    layout.setSpacing(10)
    return frame, layout


class RoomList(QTreeWidget):
    """整行都能勾选，避免要求使用者准确点中小方框。"""
    def mousePressEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        self.pressed_item = item
        self.pressed_state = item.checkState(0) if item else None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        previous = getattr(self, "pressed_state", None)
        super().mouseReleaseEvent(event)
        if (event.button() == Qt.MouseButton.LeftButton and item is not None
                and item is getattr(self, "pressed_item", None) and item.checkState(0) == previous):
            item.setCheckState(0, Qt.CheckState.Unchecked if previous == Qt.CheckState.Checked else Qt.CheckState.Checked)
        self.pressed_item = None


class PreviewDialog(QDialog):
    def __init__(self, parts, options, parent=None, current=None):
        super().__init__(parent)
        self.setWindowTitle("查看料单")
        self.resize(960, 820)
        self.setMinimumSize(720, 600)
        self.order_parts = orders(parts)
        self.options = options
        self.pdf_buffers = []
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(label("地址："))
        self.order_combo = QComboBox()
        self.order_combo.addItems(list(self.order_parts))
        top.addWidget(self.order_combo, 1)
        self.format_combo = QComboBox()
        self.format_combo.addItems(["详细版", "简版"])
        self.format_combo.setCurrentIndex(1 if options.simple else 0)
        self.format_combo.setAccessibleName("料单版本")
        top.addWidget(self.format_combo)
        self.page_info = label("", "muted")
        top.addWidget(self.page_info)
        layout.addLayout(top)
        self.pdf_view = QPdfView()
        self.pdf_doc = QPdfDocument(self)
        self.pdf_view.setDocument(self.pdf_doc)
        self.pdf_view.setPageMode(QPdfView.PageMode.MultiPage)
        self.pdf_view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        layout.addWidget(self.pdf_view, 1)
        bottom = QHBoxLayout()
        bottom.addWidget(button("整页显示", lambda: self.pdf_view.setZoomMode(QPdfView.ZoomMode.FitInView)))
        bottom.addWidget(button("放大查看", lambda: self.pdf_view.setZoomMode(QPdfView.ZoomMode.FitToWidth)))
        bottom.addStretch()
        bottom.addWidget(button("返回", self.accept, True))
        layout.addLayout(bottom)
        if current in self.order_parts:
            self.order_combo.setCurrentText(current)
        self.order_combo.currentTextChanged.connect(self.update_preview)
        self.format_combo.currentIndexChanged.connect(self.change_format)
        self.update_preview()

    def change_format(self, index):
        self.options = replace(self.options, simple=index == 1)
        self.update_preview()

    def update_preview(self, *_):
        self.setWindowTitle("查看简版料单" if self.options.simple else "查看详细版料单")
        content = pdf_bytes(self.order_parts[self.order_combo.currentText()], self.options)
        self.pdf_doc.close()
        # 页面在后台渲染，旧缓冲区保留到对话框销毁。
        buffer = QBuffer(self.pdf_doc)
        buffer.setData(content)
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self.pdf_buffers.append(buffer)
        self.pdf_doc.load(buffer)
        if self.pdf_doc.status() != QPdfDocument.Status.Ready:
            raise RuntimeError("料单预览打开失败")
        self.page_info.setText(f"共 {self.pdf_doc.pageCount()} 页")

    def done(self, result):
        self.pdf_doc.close()
        super().done(result)


class SettingsDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("更多设置")
        self.resize(880, 700)
        self.setMinimumSize(780, 600)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs, 1)
        general = QWidget()
        g = QVBoxLayout(general)
        g.setContentsMargins(20, 20, 20, 20)
        g.setSpacing(12)
        g.addWidget(label("料单标题", "caption"))
        self.title_edit = QLineEdit(window.options.title)
        self.title_edit.setMaxLength(30)
        g.addWidget(self.title_edit)
        g.addSpacing(6)
        g.addWidget(label("料单保存位置", "caption"))
        output = QHBoxLayout()
        self.output_edit = QLineEdit(window.output_description())
        self.output_edit.setReadOnly(True)
        self.output_edit.setToolTip("自动保存到对应 JSON 的文件夹；同地址跨多个文件夹时，保存到第一份参与生成的 JSON 所在文件夹。")
        output.addWidget(self.output_edit, 1)
        g.addLayout(output)
        self.size_combo = QComboBox()
        self.size_combo.addItems(["成品尺寸", "开料尺寸"])
        self.size_combo.setCurrentIndex(1 if window.options.mode == "cut" else 0)
        size_row = QHBoxLayout()
        size_row.addWidget(label("料单使用的尺寸", "caption"))
        size_row.addWidget(self.size_combo, 1)
        g.addLayout(size_row)
        g.addSpacing(4)
        g.addWidget(label("生成选项", "caption"))
        self.selected_only = QCheckBox("只生成文件里已选中的板件")
        self.selected_only.setChecked(window.selected_only)
        self.dedupe = QCheckBox("重复板件只计算一次")
        self.dedupe.setToolTip("同一地址、订单和板件唯一编号重复，且数量、尺寸、材料、工艺等一致时只算一份。不同板件即使尺寸相同也照常累计。")
        self.dedupe.setChecked(window.deduplicate)
        self.merge = QCheckBox("相同规格的板件合并显示")
        self.merge.setChecked(window.options.merge)
        self.cabinet = QCheckBox("板件前显示柜体名称")
        self.cabinet.setChecked(window.options.cabinet)
        self.summary_9mm = QCheckBox("9mm 板件只显示数量")
        self.summary_9mm.setChecked(window.options.summary_9mm)
        self.summary_9mm.setToolTip("详细版只保留 9mm 的材料、花色、数量和面积汇总，不列板件名称或尺寸。取消勾选可显示明细。")
        for w in [self.selected_only, self.dedupe, self.merge, self.cabinet, self.summary_9mm]:
            g.addWidget(w)
        extras = QHBoxLayout()
        extras.addWidget(button("材料汇总", window.show_summary))
        extras.addWidget(button("导出板件明细", window.export_detail))
        g.addLayout(extras)
        g.addStretch()
        tabs.addTab(general, "常用设置")

        sources = QWidget()
        s = QVBoxLayout(sources)
        s.setContentsMargins(16, 16, 16, 16)
        s.setSpacing(8)
        s.addWidget(label("取消勾选的文件，不参与生成料单。", "muted"))
        self.file_tree = QTreeWidget()
        self.file_tree.setHeaderLabels(["JSON 文件", "板件数量"])
        self.file_tree.setRootIsDecorated(False)
        self.file_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.file_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        for source in window.sources:
            folder = source.path.parent.parent if source.path.parent.name == "云排版NC" else source.path.parent
            name = folder.name if source.path.stem in ("_WebBluen", "WebBluen") else source.path.name
            item = QTreeWidgetItem([name, str(sum(p.quantity for p in source.parts if p.selected))])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(0, Qt.ItemDataRole.UserRole, source.path)
            item.setCheckState(0, Qt.CheckState.Checked if source.path in window.enabled_paths else Qt.CheckState.Unchecked)
            item.setToolTip(0, str(source.path))
            self.file_tree.addTopLevelItem(item)
        s.addWidget(self.file_tree, 1)
        if window.data_error or any(source.warnings for source in window.sources):
            s.addWidget(button("查看文件提示", window.show_problem))
        tabs.addTab(sources, "已选 JSON")
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(button("取消", self.reject))
        footer.addWidget(button("保存设置", self.accept, True))
        layout.addLayout(footer)

    def apply_to(self, window):
        window.options = ReportOptions(self.title_edit.text().strip() or "产品物料单", self.merge.isChecked(),
            self.cabinet.isChecked(), "cut" if self.size_combo.currentIndex() else "finished",
            summary_9mm=self.summary_9mm.isChecked())
        window.selected_only = self.selected_only.isChecked()
        window.deduplicate = self.dedupe.isChecked()
        window.enabled_paths = {self.file_tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole)
            for i in range(self.file_tree.topLevelItemCount())
            if self.file_tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked}
        window.settings.setValue("title", window.options.title)
        window.settings.setValue("summary_9mm", window.options.summary_9mm)
        window.refresh()


class MainWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.setWindowTitle("料单工坊")
        self.resize(660, 740)
        self.setMinimumSize(600, 620)
        self.setAcceptDrops(True)
        self.settings = settings if settings is not None else QSettings("MaterialWorkshop", "Liaodan")
        self.options = ReportOptions(str(self.settings.value("title", "产品物料单")),
            summary_9mm=self.settings.value("summary_9mm", True, type=bool))
        self.selected_only, self.deduplicate = True, True
        self.sources: list[Source] = []
        self.enabled_paths = set()
        self.room_selection = {}
        self.dataset = Dataset(())
        self.data_error = ""
        self.last_generated = []
        self.busy = False
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="material-job")
        self.job_future = None
        self.job_messages = Queue()
        self.job_timer = QTimer(self)
        self.job_timer.timeout.connect(self.poll_job)
        self._make_ui()
        self.refresh()

    def _make_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(14)

        heading = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_box.addWidget(label("料单工坊", "brand"))
        title_box.addWidget(label("把 NC 导出的 JSON 变成 PDF 料单", "subtitle"))
        heading.addLayout(title_box)
        heading.addStretch()
        self.settings_btn = button("更多设置", self.show_settings)
        self.settings_btn.setObjectName("settings")
        self.settings_btn.setIcon(QIcon(str(ASSETS / "gear.svg")))
        self.settings_btn.setIconSize(QSize(16, 16))
        heading.addWidget(self.settings_btn)
        layout.addLayout(heading)

        source_card, sc = card()
        source_heading = QHBoxLayout()
        source_heading.addWidget(step_badge(1))
        source_heading.addWidget(label("选择 JSON 文件", "step"))
        source_heading.addStretch()
        self.source_info = label("未选择 JSON", "source")
        self.source_info.setWordWrap(True)
        self.source_info.setMaximumWidth(420)
        self.source_info.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        source_heading.addWidget(self.source_info, 1)
        sc.addLayout(source_heading)
        choose = QHBoxLayout()
        self.import_btn = button("选择 JSON", self.choose_files, True)
        self.import_btn.setMinimumWidth(180)
        self.import_btn.setMinimumHeight(46)
        self.import_btn.setIcon(QIcon(str(ASSETS / "file-plus.svg")))
        self.import_btn.setIconSize(QSize(18, 18))
        choose.addWidget(self.import_btn)
        choose.addStretch()
        choose.addWidget(label("可一次选择多个文件，也可以直接把 JSON 拖进窗口", "hint"))
        sc.addLayout(choose)
        layout.addWidget(source_card)

        order_card, oc = card()
        order_heading = QHBoxLayout()
        order_heading.addWidget(step_badge(2))
        order_heading.addWidget(label("勾选要生成的房间", "step"))
        order_heading.addStretch()
        order_heading.addWidget(label("点整行即可勾选或取消", "hint"))
        self.all_rooms = QCheckBox("全选")
        self.all_rooms.setTristate(True)
        self.all_rooms.setAccessibleName("全选房间")
        self.all_rooms.clicked.connect(self.check_rooms)
        order_heading.addWidget(self.all_rooms)
        oc.addLayout(order_heading)
        self.room_stack = QStackedWidget()
        self.room_stack.setMinimumHeight(160)
        empty = QWidget()
        empty_layout = QVBoxLayout(empty)
        empty_title = label("尚未选择 JSON", "empty")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_hint = label("点击上方「选择 JSON」，或把 JSON 文件拖进窗口", "emptyHint")
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch()
        empty_layout.addWidget(empty_title)
        empty_layout.addSpacing(4)
        empty_layout.addWidget(empty_hint)
        empty_layout.addStretch()
        self.room_stack.addWidget(empty)
        self.room_tree = RoomList()
        self.room_tree.setHeaderLabels(["房间名称", "所属地址", "板件数量"])
        self.room_tree.setRootIsDecorated(False)
        self.room_tree.setAlternatingRowColors(True)
        self.room_tree.setWordWrap(True)
        self.room_tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.room_tree.header().setStretchLastSection(False)
        self.room_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.room_tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.room_tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.room_tree.headerItem().setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.room_tree.itemChanged.connect(self.room_changed)
        self.room_stack.addWidget(self.room_tree)
        oc.addWidget(self.room_stack, 1)
        layout.addWidget(order_card, 1)

        self.notice = label("", "notice")
        self.notice.setWordWrap(True)
        self.notice.hide()
        self.notice_row = QWidget()
        notice_layout = QHBoxLayout(self.notice_row)
        notice_layout.setContentsMargins(0, 0, 0, 0)
        notice_layout.addWidget(self.notice, 1)
        view_reason = button("查看原因", self.show_problem)
        view_reason.setObjectName("bannerBtn")
        notice_layout.addWidget(view_reason)
        self.notice_row.hide()
        layout.addWidget(self.notice_row)
        footer_card, fc = card()
        footer_heading = QHBoxLayout()
        footer_heading.addWidget(step_badge(3))
        self.footer_title = label("生成料单", "step")
        footer_heading.addWidget(self.footer_title)
        footer_heading.addStretch()
        self.selection_info = label("", "selection")
        footer_heading.addWidget(self.selection_info)
        fc.addLayout(footer_heading)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.preview_btn = button("查看料单", self.view_or_open)
        self.preview_btn.setObjectName("preview")
        self.preview_btn.setMinimumHeight(48)
        actions.addWidget(self.preview_btn)
        self.simple_btn = button("生成简版", self.export_simple)
        self.simple_btn.setObjectName("simpleGenerate")
        self.simple_btn.setMinimumHeight(48)
        self.simple_btn.setToolTip("材料、厚度、特殊工艺汇总；不列具体板件")
        actions.addWidget(self.simple_btn, 1)
        self.export_btn = button("生成详细版", self.export, True)
        self.export_btn.setObjectName("generate")
        self.export_btn.setMinimumHeight(48)
        self.export_btn.setToolTip("包含板件名称、数量和尺寸明细")
        actions.addWidget(self.export_btn, 1)
        fc.addLayout(actions)
        layout.addWidget(footer_card)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(160)
        self.progress.setMaximumHeight(8)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        action = QAction("选择 JSON", self)
        action.setShortcut("Ctrl+O")
        action.triggered.connect(self.choose_files)
        self.addAction(action)
        self.import_btn.setFocus()

    def selected_sources(self):
        return [s for s in self.sources if s.path in self.enabled_paths]

    def report_options(self):
        return self.options

    def refresh(self, reset_selection=False):
        if reset_selection:
            self.room_selection.clear()
        self.last_generated = []
        self.notice.hide()
        self.notice_row.hide()
        self.notice.setStyleSheet("")
        self.data_error = ""
        try:
            self.dataset = combine(self.selected_sources(), self.selected_only, self.deduplicate, self.options.mode)
        except Exception as e:
            self.dataset = Dataset(())
            self.data_error = str(e)
            explanation = ("文件中的重复板件数据不一致，请在「更多设置」里检查选择的文件。"
                if isinstance(e, DataConflictError) else "这份文件暂时无法生成料单，请查看原因。")
            self.notice.setObjectName("notice")
            self.notice.setText(explanation)
            self.notice.setToolTip(self.data_error)
            self.notice.show()
            self.notice_row.show()
        self.room_tree.blockSignals(True)
        self.room_tree.clear()
        address_parts = orders(self.dataset.parts)
        self.room_tree.setColumnHidden(1, len(address_parts) <= 1)
        if not self.isMaximized():
            self.resize(800 if len(address_parts) > 1 else 660, self.height())
        for address, op in address_parts.items():
            for room, rp in rooms(op).items():
                key = (address, room)
                self.room_selection.setdefault(key, True)
                item = QTreeWidgetItem([room, address, f"{sum(p.quantity for p in rp)} 块"])
                item.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item.setData(0, Qt.ItemDataRole.UserRole, key)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Checked if self.room_selection[key] else Qt.CheckState.Unchecked)
                item.setToolTip(0, room)
                item.setToolTip(1, address)
                self.room_tree.addTopLevelItem(item)
        self.room_tree.blockSignals(False)
        self.room_stack.setCurrentIndex(1 if self.dataset.parts else 0)
        if self.sources:
            info = f"已选 {len(self.selected_sources())} 个 JSON"
            if len(address_parts) == 1:
                address = next(iter(address_parts))
                self.source_info.setText(info + "\n" + self.source_info.fontMetrics().elidedText(
                    "地址：" + address, Qt.TextElideMode.ElideRight, 290))
            else:
                self.source_info.setText(info + f"\n{len(address_parts)} 个地址 · {self.room_tree.topLevelItemCount()} 个房间")
            self.source_info.setToolTip("\n".join(address_parts) + "\n\n" + "\n".join(str(s.path) for s in self.selected_sources()))
        else:
            self.source_info.setText("未选择 JSON")
            self.source_info.setToolTip("")
        self.preview_btn.setText("查看料单")
        self.update_export_state()
        self.statusBar().showMessage("请选择 JSON" if not self.sources else self.save_location_text())

    def room_changed(self, item, *_):
        key = item.data(0, Qt.ItemDataRole.UserRole)
        self.room_selection[key] = item.checkState(0) == Qt.CheckState.Checked
        self.last_generated = []
        self.notice.hide()
        self.notice_row.hide()
        self.preview_btn.setText("查看料单")
        self.update_export_state()

    def checked_parts(self):
        return [p for p in self.dataset.parts if self.room_selection.get((p.address, p.room), True)]

    def check_rooms(self, checked):
        if self.busy:
            return
        self.room_tree.blockSignals(True)
        for i in range(self.room_tree.topLevelItemCount()):
            item = self.room_tree.topLevelItem(i)
            item.setCheckState(0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self.room_selection[item.data(0, Qt.ItemDataRole.UserRole)] = checked
        self.room_tree.blockSignals(False)
        self.last_generated = []
        self.preview_btn.setText("查看料单")
        self.update_export_state()

    def save_location_text(self):
        return "保存到：JSON 所在文件夹"

    def output_description(self):
        folders = set(source_output_folders(self.checked_parts()).values())
        if len(folders) == 1:
            return str(next(iter(folders)))
        return "各地址对应的 JSON 所在文件夹" if folders else "与选择的 JSON 在同一文件夹"

    def default_output_folder(self):
        folders = source_output_folders(self.checked_parts())
        if folders:
            return next(iter(folders.values()))
        sources = self.selected_sources()
        return sources[0].path.parent if sources else Path(self.initial_input_dir())

    def update_export_state(self):
        parts = self.checked_parts()
        valid = bool(parts) and not self.data_error and not self.busy
        states = [self.room_tree.topLevelItem(i).checkState(0) for i in range(self.room_tree.topLevelItemCount())]
        all_state = Qt.CheckState.Unchecked if not parts else (Qt.CheckState.Checked if all(s == Qt.CheckState.Checked for s in states) else Qt.CheckState.PartiallyChecked)
        self.all_rooms.blockSignals(True)
        self.all_rooms.setCheckState(all_state)
        self.all_rooms.blockSignals(False)
        self.all_rooms.setEnabled(bool(states) and not self.busy)
        self.room_tree.setEnabled(not self.busy)
        self.export_btn.setEnabled(valid)
        self.simple_btn.setEnabled(valid)
        self.preview_btn.setEnabled(valid or bool(self.last_generated) and not self.busy)
        self.footer_title.setText(("简版已生成" if getattr(self, "last_generated_simple", False) else "详细版已生成") if self.last_generated else "生成料单")
        self.footer_title.setStyleSheet("color: #15803d;" if self.last_generated else "")
        if self.busy:
            self.selection_info.setText("正在处理，请稍等…")
        elif self.last_generated:
            self.selection_info.setText(f"已生成 {len(self.last_generated)} 份料单")
        elif parts:
            self.selection_info.setText(f"已选 {len({(p.address, p.room) for p in parts})} 个房间 · {sum(p.quantity for p in parts)} 块")
        else:
            self.selection_info.setText("请先选择 JSON" if not self.sources else "请勾选一个房间")

    def initial_input_dir(self):
        desktop = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation))
        default = desktop / "NC文件汇总"
        return str(self.settings.value("input", str(default if default.exists() else desktop)))

    def choose_files(self):
        if self.busy:
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "选择 JSON", self.initial_input_dir(), "JSON 文件 (*.json *.JSON)")
        if paths:
            self.settings.setValue("input", str(Path(paths[0]).parent))
            try:
                self.import_paths(paths)
            except ValueError as e:
                QMessageBox.warning(self, "请选择 JSON", str(e))

    def run_job(self, fn, done):
        if self.busy:
            return
        self.busy = True
        for w in [self.import_btn, self.settings_btn]:
            w.setEnabled(False)
        self.progress.show()
        self.update_export_state()
        self.job_done = done
        self.job_future = self.executor.submit(fn, self.job_messages.put)
        self.job_timer.start(60)

    def poll_job(self):
        while True:
            try:
                self.statusBar().showMessage(self.job_messages.get_nowait())
            except Empty:
                break
        if self.job_future is not None and self.job_future.done():
            self.job_timer.stop()
            future, self.job_future = self.job_future, None
            try:
                self.job_done(future.result())
            except Exception as e:
                QMessageBox.warning(self, "操作没有完成", str(e))
            finally:
                self.busy = False
                for w in [self.import_btn, self.settings_btn]:
                    w.setEnabled(True)
                self.progress.hide()
                self.update_export_state()

    def import_paths(self, paths):
        paths = list(paths)
        if not paths or any(not Path(path).is_file() or Path(path).suffix.lower() != ".json" for path in paths):
            raise ValueError("只能选择 JSON 文件，请重新选择。")
        def work(progress):
            files = discover(paths)
            if not files:
                raise ValueError("没有选择 JSON 文件，请重新选择。")
            loaded, errors = [], []
            for i, path in enumerate(files, 1):
                progress(f"正在读取文件 {i}/{len(files)}，请稍等…")
                try:
                    loaded.append(parse_file(path))
                except Exception as e:
                    errors.append(str(e))
            return loaded, errors
        def done(result):
            loaded, errors = result
            # 重新选文件即换一单；取消选择或全部失败时保留上次结果。
            if loaded:
                self.sources = loaded
                self.enabled_paths = {s.path for s in loaded}
                self.refresh(reset_selection=True)
            if errors:
                msg = QMessageBox(self)
                msg.setWindowTitle("有文件无法读取")
                msg.setText(f"已读取 {len(loaded)} 个文件，另有 {len(errors)} 个文件无法读取。")
                msg.setInformativeText("请检查是否选中了正确的料单数据文件。")
                msg.setDetailedText("\n\n".join(errors))
                msg.addButton("知道了", QMessageBox.ButtonRole.AcceptRole)
                msg.exec()
        self.run_job(work, done)

    def show_settings(self):
        if self.busy:
            return
        dialog = SettingsDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            dialog.apply_to(self)
        dialog.deleteLater()

    def show_problem(self):
        details = self.data_error or "\n".join(f"{s.path.name}：{'；'.join(s.warnings)}" for s in self.sources if s.warnings)
        msg = QMessageBox(self)
        msg.setWindowTitle("文件提示")
        msg.setText(details or "文件没有需要处理的问题。")
        msg.addButton("返回", QMessageBox.ButtonRole.AcceptRole)
        msg.exec()

    def make_preview(self):
        parts = self.checked_parts()
        item = self.room_tree.currentItem()
        current = item.data(0, Qt.ItemDataRole.UserRole)[0] if item else None
        return PreviewDialog(parts, self.options, self, current)

    def view_or_open(self):
        if self.busy:
            return
        if self.last_generated:
            self.open_generated_files()
            return
        if self.checked_parts():
            try:
                dialog = self.make_preview()
                dialog.exec()
                dialog.deleteLater()
            except Exception as e:
                QMessageBox.warning(self, "料单暂时无法显示", str(e))

    def export(self):
        self.export_report(simple=False)

    def export_simple(self):
        self.export_report(simple=True)

    def export_report(self, simple):
        parts = self.checked_parts()
        if not parts or self.busy:
            return
        folders, options = source_output_folders(parts), replace(self.options, simple=simple)
        report_name = "简版料单" if simple else "料单"
        def work(progress):
            result = []
            order_map = orders(parts)
            for i, (address, op) in enumerate(order_map.items(), 1):
                progress(f"正在生成第 {i}/{len(order_map)} 份{report_name}，请稍等…")
                result.extend(export_pdfs(op, folders[address], options))
            return result
        def done(paths):
            self.last_generated = paths
            self.last_generated_simple = simple
            self.notice.hide()
            self.notice_row.hide()
            self.preview_btn.setText("打开料单")
            self.statusBar().showMessage(f"{report_name}已保存到 JSON 所在文件夹")
            self.open_generated_files()
        self.run_job(work, done)

    def open_generated_files(self):
        try:
            open_in_edge(self.last_generated)
        except OSError as e:
            QMessageBox.warning(self, "料单已生成，Edge 未打开", str(e))

    def show_summary(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("材料汇总")
        dialog.resize(880, 650)
        layout = QVBoxLayout(dialog)
        table = QTableWidget(0, 5)
        table.setHorizontalHeaderLabels(["材料", "花色", "厚度", "数量", "面积(㎡)"])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().hide()
        table.horizontalHeader().setStretchLastSection(True)
        for i, ((m, color, t), mp) in enumerate(materials(self.checked_parts()).items()):
            table.insertRow(i)
            values = [m, color, fmt(t), str(sum(p.quantity for p in mp)), f"{sum((p.area for p in mp), Decimal(0)):.3f}"]
            for j, value in enumerate(values):
                table.setItem(i, j, QTableWidgetItem(value))
        table.resizeColumnsToContents()
        layout.addWidget(table)
        layout.addWidget(button("返回", dialog.accept, True))
        dialog.exec()
        dialog.deleteLater()

    def export_detail(self):
        parts = self.checked_parts()
        if not parts or self.busy:
            return
        path, _ = QFileDialog.getSaveFileName(self, "保存板件明细", str(self.default_output_folder() / "板件明细.csv"), "明细文件 (*.csv)")
        if path:
            try:
                export_csv(parts, Path(path))
                QMessageBox.information(self, "已保存", "板件明细已保存，可使用 Excel 或 WPS 打开。")
            except Exception as e:
                QMessageBox.warning(self, "明细没有保存", str(e))

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if urls and not self.busy and all(u.isLocalFile() and Path(u.toLocalFile()).is_file()
                and Path(u.toLocalFile()).suffix.lower() == ".json" for u in urls):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            try:
                self.import_paths(paths)
                event.acceptProposedAction()
            except ValueError as e:
                QMessageBox.warning(self, "请选择 JSON", str(e))

    def closeEvent(self, event):
        if self.busy:
            self.statusBar().showMessage("正在处理，请稍等，完成后即可关闭窗口。")
            event.ignore()
            return
        self.job_timer.stop()
        self.executor.shutdown(wait=False)
        super().closeEvent(event)


def configure_application(app):
    app.setApplicationName("料单工坊")
    font = ASSETS / "NotoSansSC-Regular.ttf"
    if font.exists():
        QFontDatabase.addApplicationFont(str(font))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE.replace("$CHECK_ICON", (ASSETS / "check.svg").as_posix())
        .replace("$PARTIAL_ICON", (ASSETS / "check-partial.svg").as_posix())
        .replace("$ARROW_ICON", (ASSETS / "chevron-down.svg").as_posix()))
    app.setFont(QFont("Noto Sans SC", 14))
    icon = ASSETS / "icon.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))


def main():
    app = QApplication(sys.argv)
    configure_application(app)
    window = MainWindow()
    window.show()
    return app.exec()
