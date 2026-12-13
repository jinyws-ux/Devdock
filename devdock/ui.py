from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QCloseEvent, QCursor, QIcon
from PyQt6.QtNetwork import QHostAddress, QTcpServer
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .config import (
    AppEntry,
    DEFAULT_CONFIG_PATH,
    DevDockConfig,
    ExtensionOverride,
    SkinPatchEntry,
    load_config,
    save_config,
)
from .extensions import (
    ExtensionItem,
    SkinPatchStatus,
    check_all_skin_patches,
    check_extensions_updates,
    detect_client_versions,
    run_extension_update,
    run_skin_patch_action,
    scan_extensions,
)
from .icons import ensure_icon
from .orchestrator import AppStatus, SuiteOrchestrator
from .projects import ProjectInfo, open_in_explorer, open_in_terminal, scan_projects
from .win32_proc import list_installed_start_apps, resolve_lnk_target

DARK_QSS = """
QWidget {
    background-color: #0F1117;
    color: #E5E7EB;
    font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;
    font-size: 13px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: #0F1117;
    width: 6px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2C3347;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QFrame#Card {
    background-color: #161A24;
    border: 1px solid #242A3A;
    border-radius: 10px;
}
QFrame#Card:hover {
    border-color: #343E57;
}
QFrame#ProjectCard {
    background-color: #141821;
    border: 1px solid #222736;
    border-radius: 9px;
}
QFrame#ProjectCard:hover {
    border-color: #334155;
}
QLabel#Title {
    font-size: 17px;
    font-weight: 700;
    color: #F8FAFC;
}
QLabel#SectionTitle {
    font-size: 12px;
    font-weight: 600;
    color: #94A3B8;
    letter-spacing: 0.5px;
}
QLabel#Muted {
    color: #8B95A8;
    font-size: 11px;
}
QLabel#BadgeGit {
    background-color: #1E293B;
    color: #93C5FD;
    border: 1px solid #2D3E56;
    border-radius: 5px;
    padding: 1px 6px;
    font-size: 11px;
}
QLabel#BadgeClean {
    background-color: #122B22;
    color: #34D399;
    border: 1px solid #1E4738;
    border-radius: 5px;
    padding: 1px 6px;
    font-size: 11px;
}
QLabel#BadgeDirty {
    background-color: #2E2312;
    color: #FBBF24;
    border: 1px solid #4D3A1A;
    border-radius: 5px;
    padding: 1px 6px;
    font-size: 11px;
}
QLabel#BadgeOrder {
    background-color: #1E2433;
    color: #94A3B8;
    border-radius: 4px;
    padding: 1px 5px;
    font-size: 10px;
}
QComboBox, QLineEdit, QSpinBox {
    background-color: #161A24;
    border: 1px solid #2A3144;
    border-radius: 7px;
    padding: 5px 8px;
    color: #F1F5F9;
}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover {
    border-color: #475569;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #161A24;
    border: 1px solid #2A3144;
    selection-background-color: #263149;
}
QPushButton {
    background-color: #1D2230;
    border: 1px solid #2D3548;
    border-radius: 7px;
    padding: 6px 11px;
    color: #E2E8F0;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #262E40;
    border-color: #3E4A66;
}
QPushButton:disabled {
    color: #5B6478;
    background-color: #151822;
    border-color: #202534;
}
QPushButton#PrimaryStart {
    background-color: #15803D;
    border: 1px solid #22C55E;
    color: #FFFFFF;
    font-weight: 600;
    padding: 8px 14px;
}
QPushButton#PrimaryStart:hover {
    background-color: #16A34A;
}
QPushButton#PrimaryStop {
    background-color: #7F1D1D;
    border: 1px solid #EF4444;
    color: #FFFFFF;
    font-weight: 600;
    padding: 8px 14px;
}
QPushButton#PrimaryStop:hover {
    background-color: #991B1B;
}
QPushButton#MiniBtn {
    padding: 4px 8px;
    font-size: 11px;
    border-radius: 6px;
}
QPushButton#MiniDanger {
    padding: 4px 8px;
    font-size: 11px;
    border-radius: 6px;
    background-color: #2B171B;
    border-color: #5C242C;
    color: #FCA5A5;
}
QPushButton#MiniDanger:hover {
    background-color: #451A20;
    border-color: #991B1B;
}
QLabel#StatusBar {
    background-color: #131620;
    border: 1px solid #202636;
    border-radius: 7px;
    padding: 6px 10px;
    color: #94A3B8;
    font-size: 11px;
}
QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabBar::tab {
    background-color: #151924;
    color: #94A3B8;
    border: 1px solid #23293A;
    border-radius: 7px;
    padding: 6px 14px;
    margin-right: 6px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #1E293B;
    color: #F8FAFC;
    border-color: #3B82F6;
}
QTabBar::tab:hover:!selected {
    background-color: #1B2130;
    color: #E2E8F0;
}
QLabel#BannerOk {
    background-color: #131926;
    border: 1px solid #253047;
    border-radius: 8px;
    padding: 7px 10px;
    color: #93C5FD;
    font-size: 12px;
}
QLabel#BannerWarn {
    background-color: #2A2010;
    border: 1px solid #784D12;
    border-radius: 8px;
    padding: 7px 10px;
    color: #FCD34D;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#MiniAccent {
    padding: 4px 8px;
    font-size: 11px;
    border-radius: 6px;
    background-color: #143326;
    border-color: #22C55E;
    color: #86EFAC;
}
QPushButton#MiniAccent:hover {
    background-color: #1A4734;
}
"""


class FuncWorker(QThread):
    finished_with_result = pyqtSignal(object)
    progress = pyqtSignal(str)

    def __init__(self, fn: Callable[..., object], *args: object) -> None:
        super().__init__()
        self._fn = fn
        self._args = args

    def run(self) -> None:
        try:
            res = self._fn(*self._args)
            self.finished_with_result.emit(res)
        except Exception as exc:
            self.finished_with_result.emit(exc)


class StartAppsPickerDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("选择已安装的 Windows / MSIX 应用")
        self.resize(480, 440)
        self.selected_item: tuple[str, str] | None = None
        self._all_items: list[tuple[str, str]] = []

        layout = QVBoxLayout(self)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("输入名称或包名过滤（例如 DeepSeek、ChatGPT、Cursor）...")
        self.search_input.textChanged.connect(self._filter_list)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._accept_current)
        layout.addWidget(self.list_widget)

        self.info_label = QLabel("正在读取本机开始菜单应用列表...")
        self.info_label.setObjectName("Muted")
        layout.addWidget(self.info_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("选择")
        ok_btn.setObjectName("PrimaryStart")
        ok_btn.clicked.connect(self._accept_current)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

        self._worker = FuncWorker(list_installed_start_apps)
        self._worker.finished_with_result.connect(self._on_loaded)
        self._worker.start()

    def _on_loaded(self, result: object) -> None:
        if isinstance(result, list):
            self._all_items = result
            self.info_label.setText(f"共找到 {len(self._all_items)} 个已安装应用，双击或点击选择")
            self._filter_list(self.search_input.text())
        else:
            self.info_label.setText("读取应用列表失败，请改用手动选择 .exe")

    def _filter_list(self, text: str) -> None:
        q = text.strip().lower()
        self.list_widget.clear()
        for name, app_id in self._all_items:
            if not q or q in name.lower() or q in app_id.lower():
                item = QListWidgetItem(f"{name}   [{app_id}]")
                item.setData(Qt.ItemDataRole.UserRole, (name, app_id))
                self.list_widget.addItem(item)

    def _accept_current(self) -> None:
        cur = self.list_widget.currentItem()
        if not cur:
            return
        self.selected_item = cur.data(Qt.ItemDataRole.UserRole)
        self.accept()


class AppEditDialog(QDialog):
    def __init__(self, app: AppEntry | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._original = app
        self.delete_requested = False
        self.setWindowTitle("编辑程序" if app else "添加开发/生产程序")
        self.resize(470, 390)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit(app.name if app else "")
        self.name_edit.setPlaceholderText("例如：DSH 客户端 / Postman / Cursor")
        form.addRow("显示名称", self.name_edit)

        self.type_combo = QComboBox()
        self.type_combo.addItem("桌面程序 (.exe / 快捷方式)", "exe")
        self.type_combo.addItem("Windows 商店 / MSIX 应用", "msix")
        self.type_combo.addItem("后台命令行服务 (无黑框)", "cli_service")
        if app:
            idx = self.type_combo.findData(app.type)
            if idx >= 0:
                self.type_combo.setCurrentIndex(idx)
        form.addRow("启动类型", self.type_combo)

        target_box = QHBoxLayout()
        self.target_edit = QLineEdit(app.target if app else "")
        self.target_edit.setPlaceholderText("程序 .exe 路径 / MSIX AUMID / 启动命令")
        browse_btn = QPushButton("浏览...")
        browse_btn.setObjectName("MiniBtn")
        browse_btn.clicked.connect(self._browse_exe)
        msix_btn = QPushButton("选已装应用")
        msix_btn.setObjectName("MiniBtn")
        msix_btn.clicked.connect(self._pick_msix)
        target_box.addWidget(self.target_edit, 1)
        target_box.addWidget(browse_btn)
        target_box.addWidget(msix_btn)
        form.addRow("启动目标", target_box)

        self.match_names_edit = QLineEdit(", ".join(app.match_names) if app else "")
        self.match_names_edit.setPlaceholderText("可选：用于进程检测与清理（如 MyApp.exe），留空自动推导")
        form.addRow("匹配进程名", self.match_names_edit)

        self.match_paths_edit = QLineEdit(", ".join(app.match_paths) if app else "")
        self.match_paths_edit.setPlaceholderText("可选：目录特征（防误杀同名进程），留空自动推导")
        form.addRow("匹配路径", self.match_paths_edit)

        self.order_spin = QSpinBox()
        self.order_spin.setRange(1, 99)
        self.order_spin.setValue(app.start_order if app else 20)
        self.order_spin.setToolTip("数字越小越先启动、越晚关闭（例如 Agent HUD=10，普通客户端=20）")
        form.addRow("启动顺序", self.order_spin)

        self.headless_check = QCheckBox("允许无可见主窗口运行（如托盘/刘海/后台服务）")
        self.headless_check.setChecked(app.headless_ok if app else False)
        form.addRow("", self.headless_check)

        self.enabled_check = QCheckBox("纳入「一键开工 / 一键收工」")
        self.enabled_check.setChecked(app.enabled if app else True)
        form.addRow("", self.enabled_check)

        self.notes_edit = QLineEdit(app.notes if app else "")
        self.notes_edit.setPlaceholderText("备注（可选）")
        form.addRow("备注", self.notes_edit)

        layout.addLayout(form)
        layout.addStretch()

        btn_row = QHBoxLayout()
        if app:
            del_btn = QPushButton("删除程序")
            del_btn.setObjectName("MiniDanger")
            del_btn.clicked.connect(self._on_delete)
            btn_row.addWidget(del_btn)
        btn_row.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("保存")
        save_btn.setObjectName("PrimaryStart")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def _browse_exe(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择可执行文件或快捷方式",
            str(Path.home()),
            "应用程序或快捷方式 (*.exe *.lnk);;所有文件 (*.*)",
        )
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() == ".lnk":
            target, _args, _cwd = resolve_lnk_target(path)
            if target:
                p = Path(target)
        self.type_combo.setCurrentIndex(self.type_combo.findData("exe"))
        self.target_edit.setText(str(p))
        if not self.name_edit.text().strip():
            self.name_edit.setText(p.stem)
        if not self.match_names_edit.text().strip():
            self.match_names_edit.setText(p.name)
        if not self.match_paths_edit.text().strip():
            self.match_paths_edit.setText(str(p.parent))

    def _pick_msix(self) -> None:
        dlg = StartAppsPickerDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_item:
            name, app_id = dlg.selected_item
            self.type_combo.setCurrentIndex(self.type_combo.findData("msix"))
            self.target_edit.setText(app_id)
            if not self.name_edit.text().strip():
                self.name_edit.setText(name)
            pkg_prefix = app_id.split("_")[0] if "_" in app_id else ""
            if pkg_prefix and not self.match_paths_edit.text().strip():
                self.match_paths_edit.setText(rf"\WindowsApps\{pkg_prefix}")

    def _on_delete(self) -> None:
        ans = QMessageBox.question(
            self,
            "确认删除",
            f"确定从 DevDock 移除「{self._original.name}」吗？（不会卸载本机软件）",
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.delete_requested = True
            self.accept()

    def _on_save(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "提示", "请先填写显示名称。")
            return
        self.accept()

    def build_entry(self) -> AppEntry:
        name = self.name_edit.text().strip()
        app_id = self._original.id if self._original else re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "custom-app"
        app_type = str(self.type_combo.currentData())
        target = self.target_edit.text().strip()

        names = [x.strip() for x in self.match_names_edit.text().split(",") if x.strip()]
        paths = [x.strip() for x in self.match_paths_edit.text().split(",") if x.strip()]
        if app_type == "exe" and target:
            tp = Path(target)
            if not names:
                names = [tp.name]
            if not paths and tp.parent.name:
                paths = [str(tp.parent)]

        return AppEntry(
            id=app_id,
            name=name,
            type=app_type,
            target=target,
            args=list(self._original.args) if self._original else [],
            cwd=str(Path(target).parent) if (app_type == "exe" and target) else (self._original.cwd if self._original else ""),
            start_order=int(self.order_spin.value()),
            start_delay_sec=self._original.start_delay_sec if self._original else (1.0 if self.order_spin.value() <= 10 else 0.4),
            graceful_timeout_sec=self._original.graceful_timeout_sec if self._original else 4.0,
            match_paths=paths,
            match_names=names,
            exclude_names=list(self._original.exclude_names) if self._original else [],
            ignore_parent_names=list(self._original.ignore_parent_names) if self._original else [],
            headless_ok=self.headless_check.isChecked(),
            enabled=self.enabled_check.isChecked(),
            notes=self.notes_edit.text().strip(),
        )


class ExtensionSourceDialog(QDialog):
    def __init__(self, item: ExtensionItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"配置更新源 · {item.name}")
        self.resize(440, 210)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.repo_edit = QLineEdit(item.repo)
        self.repo_edit.setPlaceholderText("GitHub 仓库（如 owner/repo 或完整链接）")
        form.addRow("GitHub 仓库", self.repo_edit)

        self.cmd_edit = QLineEdit(item.update_cmd)
        self.cmd_edit.setPlaceholderText("可选：自定义更新命令（如 git pull 或 powershell -File install.ps1）")
        form.addRow("更新命令", self.cmd_edit)

        hint = QLabel(f"本地目录：{item.path}")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        form.addRow("", hint)

        layout.addLayout(form)
        layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("保存")
        save_btn.setObjectName("PrimaryStart")
        save_btn.clicked.connect(self.accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def get_override(self) -> ExtensionOverride:
        return ExtensionOverride(
            repo=self.repo_edit.text().strip(),
            update_cmd=self.cmd_edit.text().strip(),
        )


class DevDockWindow(QWidget):
    def __init__(self, cfg: DevDockConfig, icon: QIcon) -> None:
        super().__init__()
        self.cfg = cfg
        self.icon = icon
        self.orchestrator = SuiteOrchestrator()
        self._statuses: dict[str, AppStatus] = {}
        self._projects: list[ProjectInfo] = []
        self._skin_statuses: dict[str, SkinPatchStatus] = {}
        self._extensions: list[ExtensionItem] = []
        self._client_versions: dict[str, str] = {}
        self._workers: list[QThread] = []
        self._busy = False
        self._force_quit = False

        self.setWindowTitle("DevDock · 开发套件管家")
        self.setWindowIcon(icon)
        self.resize(520, 720)
        self.setMinimumWidth(470)

        self._build_ui()
        self._setup_tray()
        self._setup_ipc()

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(3000)
        self._poll_timer.timeout.connect(self.refresh_apps)
        self._poll_timer.start()

        self.refresh_apps()
        self.refresh_projects()
        self.refresh_extensions_panel(check_skins=True)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("DevDock")
        title.setObjectName("Title")
        self.summary_label = QLabel("正在扫描本机运行状态...")
        self.summary_label.setObjectName("Muted")
        title_box.addWidget(title)
        title_box.addWidget(self.summary_label)
        header.addLayout(title_box)
        header.addStretch()

        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(190)
        self._reload_profile_combo()
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        header.addWidget(self.profile_combo)
        root.addLayout(header)

        # Tabs
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        # === Tab 1: Suite & Projects ===
        tab_suite = QWidget()
        suite_layout = QVBoxLayout(tab_suite)
        suite_layout.setContentsMargins(0, 8, 0, 0)
        suite_layout.setSpacing(10)

        action_bar = QHBoxLayout()
        action_bar.setSpacing(8)
        self.btn_start_all = QPushButton("▶ 一键开工")
        self.btn_start_all.setObjectName("PrimaryStart")
        self.btn_start_all.clicked.connect(self.trigger_start_profile)

        self.btn_stop_all = QPushButton("■ 一键收工（清残留）")
        self.btn_stop_all.setObjectName("PrimaryStop")
        self.btn_stop_all.clicked.connect(self.trigger_stop_profile)

        self.btn_add_app = QPushButton("+ 添加")
        self.btn_add_app.clicked.connect(self._open_add_app)

        self.btn_refresh = QPushButton("↻")
        self.btn_refresh.setToolTip("立即刷新软件状态与项目雷达")
        self.btn_refresh.setFixedWidth(36)
        self.btn_refresh.clicked.connect(self._refresh_all)

        action_bar.addWidget(self.btn_start_all, 1)
        action_bar.addWidget(self.btn_stop_all, 1)
        action_bar.addWidget(self.btn_add_app)
        action_bar.addWidget(self.btn_refresh)
        suite_layout.addLayout(action_bar)

        app_hdr = QHBoxLayout()
        lbl_apps = QLabel("开发与生产软件")
        lbl_apps.setObjectName("SectionTitle")
        app_hdr.addWidget(lbl_apps)
        app_hdr.addStretch()
        lbl_hint = QLabel("启动正序 · 收工逆序精准清进程树")
        lbl_hint.setObjectName("Muted")
        app_hdr.addWidget(lbl_hint)
        suite_layout.addLayout(app_hdr)

        self.apps_scroll = QScrollArea()
        self.apps_scroll.setWidgetResizable(True)
        self.apps_container = QWidget()
        self.apps_layout = QVBoxLayout(self.apps_container)
        self.apps_layout.setContentsMargins(0, 0, 2, 0)
        self.apps_layout.setSpacing(8)
        self.apps_layout.addStretch()
        self.apps_scroll.setWidget(self.apps_container)
        suite_layout.addWidget(self.apps_scroll, 3)

        proj_hdr = QHBoxLayout()
        root_text = self.cfg.projects_root or "未设置"
        self.proj_section_label = QLabel(f"项目雷达 · {root_text}")
        self.proj_section_label.setObjectName("SectionTitle")
        proj_hdr.addWidget(self.proj_section_label)
        proj_hdr.addStretch()
        btn_pick_root = QPushButton("选目录")
        btn_pick_root.setObjectName("MiniBtn")
        btn_pick_root.clicked.connect(self._pick_projects_root)
        btn_open_root = QPushButton("打开目录")
        btn_open_root.setObjectName("MiniBtn")
        btn_open_root.clicked.connect(lambda: self.cfg.projects_root and open_in_explorer(self.cfg.projects_root))
        proj_hdr.addWidget(btn_pick_root)
        proj_hdr.addWidget(btn_open_root)
        suite_layout.addLayout(proj_hdr)

        self.projects_scroll = QScrollArea()
        self.projects_scroll.setWidgetResizable(True)
        self.projects_container = QWidget()
        self.projects_layout = QVBoxLayout(self.projects_container)
        self.projects_layout.setContentsMargins(0, 0, 2, 0)
        self.projects_layout.setSpacing(7)
        self.projects_layout.addStretch()
        self.projects_scroll.setWidget(self.projects_container)
        suite_layout.addWidget(self.projects_scroll, 2)

        self.tabs.addTab(tab_suite, "套件与项目")

        # === Tab 2: Skins & Extensions ===
        tab_ext = QWidget()
        ext_layout = QVBoxLayout(tab_ext)
        ext_layout.setContentsMargins(0, 8, 0, 0)
        ext_layout.setSpacing(9)

        self.version_banner = QLabel("正在检测 Antigravity / Codex 客户端版本...")
        self.version_banner.setObjectName("BannerOk")
        self.version_banner.setWordWrap(True)
        ext_layout.addWidget(self.version_banner)

        skin_hdr = QHBoxLayout()
        lbl_skin = QLabel("皮肤补丁守卫（防客户端升级掉皮）")
        lbl_skin.setObjectName("SectionTitle")
        skin_hdr.addWidget(lbl_skin)
        skin_hdr.addStretch()
        btn_check_skins = QPushButton("体检")
        btn_check_skins.setObjectName("MiniBtn")
        btn_check_skins.clicked.connect(self.check_skins)
        self.btn_repair_all_skins = QPushButton("一键重打失效补丁")
        self.btn_repair_all_skins.setObjectName("MiniAccent")
        self.btn_repair_all_skins.clicked.connect(self._trigger_repair_needed_skins)
        skin_hdr.addWidget(btn_check_skins)
        skin_hdr.addWidget(self.btn_repair_all_skins)
        ext_layout.addLayout(skin_hdr)

        self.auto_restart_skin_chk = QCheckBox("重打补丁时自动优雅关停对应客户端，完成后自动重启")
        self.auto_restart_skin_chk.setChecked(True)
        self.auto_restart_skin_chk.setStyleSheet("color: #94A3B8; font-size: 11px;")
        ext_layout.addWidget(self.auto_restart_skin_chk)

        self.skins_scroll = QScrollArea()
        self.skins_scroll.setWidgetResizable(True)
        self.skins_scroll.setMaximumHeight(165)
        self.skins_container = QWidget()
        self.skins_layout = QVBoxLayout(self.skins_container)
        self.skins_layout.setContentsMargins(0, 0, 2, 0)
        self.skins_layout.setSpacing(7)
        self.skins_layout.addStretch()
        self.skins_scroll.setWidget(self.skins_container)
        ext_layout.addWidget(self.skins_scroll)

        ext_hdr = QHBoxLayout()
        lbl_ext = QLabel("插件 & Skill 更新雷达（Antigravity + Codex）")
        lbl_ext.setObjectName("SectionTitle")
        ext_hdr.addWidget(lbl_ext)
        ext_hdr.addStretch()

        self.ext_filter_combo = QComboBox()
        self.ext_filter_combo.addItem("全部", "all")
        self.ext_filter_combo.addItem("Antigravity", "antigravity")
        self.ext_filter_combo.addItem("DSH", "dsh")
        self.ext_filter_combo.addItem("Codex", "codex")
        self.ext_filter_combo.addItem("Claude", "claude")
        self.ext_filter_combo.setFixedWidth(105)
        self.ext_filter_combo.currentIndexChanged.connect(self._render_extensions)

        self.btn_check_updates = QPushButton("检查更新")
        self.btn_check_updates.setObjectName("MiniBtn")
        self.btn_check_updates.clicked.connect(self.trigger_check_extension_updates)

        self.btn_update_all_ext = QPushButton("一键更新全部")
        self.btn_update_all_ext.setObjectName("MiniAccent")
        self.btn_update_all_ext.clicked.connect(self.trigger_update_all_extensions)

        btn_rescan_ext = QPushButton("↻")
        btn_rescan_ext.setObjectName("MiniBtn")
        btn_rescan_ext.setFixedWidth(28)
        btn_rescan_ext.clicked.connect(lambda: self.refresh_extensions_panel(check_skins=True))

        ext_hdr.addWidget(self.ext_filter_combo)
        ext_hdr.addWidget(self.btn_check_updates)
        ext_hdr.addWidget(self.btn_update_all_ext)
        ext_hdr.addWidget(btn_rescan_ext)
        ext_layout.addLayout(ext_hdr)

        self.ext_scroll = QScrollArea()
        self.ext_scroll.setWidgetResizable(True)
        self.ext_container = QWidget()
        self.ext_layout = QVBoxLayout(self.ext_container)
        self.ext_layout.setContentsMargins(0, 0, 2, 0)
        self.ext_layout.setSpacing(7)
        self.ext_layout.addStretch()
        self.ext_scroll.setWidget(self.ext_container)
        ext_layout.addWidget(self.ext_scroll, 1)

        self.tabs.addTab(tab_ext, "插件与皮肤")

        # Status Bar
        self.status_bar = QLabel("就绪 · 点右上角 × 会缩回系统托盘继续待命")
        self.status_bar.setObjectName("StatusBar")
        root.addWidget(self.status_bar)

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.icon, self)
        self.tray.setToolTip("DevDock · 开发套件管家")
        self.tray.activated.connect(self._on_tray_activated)

        menu = QMenu()
        act_show = QAction("打开 DevDock 面板", self)
        act_show.triggered.connect(self.show_panel)
        act_start = QAction("▶ 一键开工（当前套件）", self)
        act_start.triggered.connect(self.trigger_start_profile)
        act_stop = QAction("■ 一键收工（彻底清理）", self)
        act_stop.triggered.connect(self.trigger_stop_profile)
        act_skins = QAction("🎨 打开插件与皮肤守卫", self)
        act_skins.triggered.connect(self._open_extensions_tab)
        act_cfg = QAction("打开配置文件 (suites.json)", self)
        act_cfg.triggered.connect(lambda: os.startfile(str(DEFAULT_CONFIG_PATH)))
        act_quit = QAction("彻底退出 DevDock", self)
        act_quit.triggered.connect(self.quit_app)

        menu.addAction(act_show)
        menu.addAction(act_skins)
        menu.addSeparator()
        menu.addAction(act_start)
        menu.addAction(act_stop)
        menu.addSeparator()
        menu.addAction(act_cfg)
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def _setup_ipc(self) -> None:
        self.ipc_server = QTcpServer(self)
        self.ipc_server.listen(QHostAddress.SpecialAddress.LocalHost, self.cfg.ipc_port)
        self.ipc_server.newConnection.connect(self._on_ipc_connection)

    def _on_ipc_connection(self) -> None:
        while self.ipc_server.hasPendingConnections():
            conn = self.ipc_server.nextPendingConnection()
            if not conn:
                continue
            conn.waitForReadyRead(300)
            cmd = bytes(conn.readAll()).decode("utf-8", errors="ignore").strip().upper()
            conn.disconnectFromHost()
            if cmd == "LAUNCH":
                self.show_panel()
                self.trigger_start_profile()
            elif cmd == "STOP":
                self.show_panel()
                self.trigger_stop_profile()
            else:
                self.show_panel()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.isVisible() and self.isActiveWindow():
                self.hide()
            else:
                self.show_panel()

    def show_panel(self) -> None:
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            x = avail.right() - self.width() - 16
            y = avail.bottom() - self.height() - 16
            self.move(max(avail.left() + 12, x), max(avail.top() + 12, y))
        self.show()
        self.setWindowState((self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        self.raise_()
        self.activateWindow()
        self.refresh_apps()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._force_quit:
            self.tray.hide()
            event.accept()
            return
        event.ignore()
        self.hide()
        self.tray.showMessage(
            "DevDock 已缩回托盘",
            "左键点击托盘图标可随时呼出面板，右键可彻底退出。",
            QSystemTrayIcon.MessageIcon.Information,
            1800,
        )

    def quit_app(self) -> None:
        self._force_quit = True
        self.tray.hide()
        QApplication.quit()

    def _reload_profile_combo(self) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for prof in self.cfg.profiles:
            self.profile_combo.addItem(prof.name, prof.id)
        idx = self.profile_combo.findData(self.cfg.active_profile)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)
        self.profile_combo.blockSignals(False)

    def _on_profile_changed(self) -> None:
        pid = self.profile_combo.currentData()
        if pid:
            self.cfg.active_profile = str(pid)
            save_config(self.cfg)
            self._render_apps()

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self._busy = busy
        self.btn_start_all.setEnabled(not busy)
        self.btn_stop_all.setEnabled(not busy)
        if message:
            self.status_bar.setText(message)

    def _run_bg(self, fn: Callable[..., object], on_done: Callable[[object], None], *args: object) -> None:
        worker = FuncWorker(fn, *args)
        self._workers.append(worker)

        def _cleanup(res: object) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            on_done(res)

        worker.finished_with_result.connect(_cleanup)
        worker.start()

    def _refresh_all(self) -> None:
        self.refresh_apps()
        self.refresh_projects()
        self.status_bar.setText("已刷新软件状态与项目雷达")

    def refresh_apps(self) -> None:
        apps = list(self.cfg.apps)
        self._run_bg(self.orchestrator.inspect_all, self._on_apps_inspected, apps)

    def _on_apps_inspected(self, result: object) -> None:
        if isinstance(result, dict):
            self._statuses = result
            self._render_apps()

    def refresh_projects(self) -> None:
        self._run_bg(scan_projects, self._on_projects_scanned, self.cfg.projects_root)

    def _on_projects_scanned(self, result: object) -> None:
        if isinstance(result, list):
            self._projects = result
            self._render_projects()

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _render_apps(self) -> None:
        self._clear_layout(self.apps_layout)
        profile_apps = self.cfg.get_profile_apps()
        profile_ids = {a.id for a in profile_apps}

        running_cnt = 0
        bg_cnt = 0
        total_mem = 0.0

        ordered = sorted(self.cfg.apps, key=lambda a: (0 if a.id in profile_ids else 1, a.start_order, a.name.lower()))
        for app in ordered:
            st = self._statuses.get(app.id)
            if st:
                total_mem += st.memory_mb
                if st.state == "running":
                    running_cnt += 1
                elif st.state == "background":
                    bg_cnt += 1
            self.apps_layout.addWidget(self._build_app_card(app, st, app.id in profile_ids))

        self.apps_layout.addStretch()

        bg_text = f" · {bg_cnt} 项后台残留" if bg_cnt else ""
        self.summary_label.setText(f"{running_cnt} 项运行中{bg_text} · 套件占用 {total_mem:.0f} MB")

    def _build_app_card(self, app: AppEntry, st: AppStatus | None, in_profile: bool) -> QWidget:
        card = QFrame()
        card.setObjectName("Card")
        row = QHBoxLayout(card)
        row.setContentsMargins(11, 9, 11, 9)
        row.setSpacing(10)

        state = st.state if st else ("unconfigured" if not app.is_configured else "stopped")
        dot_color = {
            "running": "#22C55E",
            "background": "#F59E0B",
            "stopped": "#475569",
            "unconfigured": "#64748B",
        }.get(state, "#475569")

        dot = QLabel("●")
        dot.setStyleSheet(f"color: {dot_color}; font-size: 13px; background: transparent;")
        dot.setFixedWidth(16)
        row.addWidget(dot)

        info_col = QVBoxLayout()
        info_col.setSpacing(2)

        top_line = QHBoxLayout()
        top_line.setSpacing(6)
        name_lbl = QLabel(app.name)
        name_lbl.setStyleSheet("font-weight: 600; color: #F1F5F9; background: transparent;")
        top_line.addWidget(name_lbl)

        if app.start_order <= 10:
            order_lbl = QLabel("优先")
            order_lbl.setObjectName("BadgeOrder")
            top_line.addWidget(order_lbl)
        if not in_profile:
            ext_lbl = QLabel("套件外")
            ext_lbl.setObjectName("BadgeOrder")
            top_line.addWidget(ext_lbl)
        top_line.addStretch()

        detail_text = st.detail if st else ("未配置路径，点编辑填入" if not app.is_configured else "检测中...")
        if state == "unconfigured":
            detail_text = "未配置路径 · 点右侧「配置」即可接入"
        sub_lbl = QLabel(detail_text)
        sub_lbl.setObjectName("Muted")
        sub_lbl.setStyleSheet("background: transparent;")

        info_col.addLayout(top_line)
        info_col.addWidget(sub_lbl)
        row.addLayout(info_col, 1)

        # Action buttons
        if state == "unconfigured":
            btn_cfg = QPushButton("配置")
            btn_cfg.setObjectName("MiniBtn")
            btn_cfg.clicked.connect(lambda _=False, a=app: self._open_edit_app(a))
            row.addWidget(btn_cfg)
        else:
            if state == "running":
                btn_go = QPushButton("唤起")
                btn_go.setObjectName("MiniBtn")
                btn_go.clicked.connect(lambda _=False, a=app: self._trigger_focus_or_start(a))
            else:
                btn_go = QPushButton("启动")
                btn_go.setObjectName("MiniBtn")
                btn_go.clicked.connect(lambda _=False, a=app: self._trigger_start_one(a))
            row.addWidget(btn_go)

            if state in ("running", "background"):
                btn_stop = QPushButton("清残留" if state == "background" else "停止")
                btn_stop.setObjectName("MiniDanger")
                btn_stop.clicked.connect(lambda _=False, a=app: self._trigger_stop_one(a))
                row.addWidget(btn_stop)

            btn_edit = QPushButton("···")
            btn_edit.setObjectName("MiniBtn")
            btn_edit.setFixedWidth(30)
            btn_edit.setToolTip("编辑或移除此程序")
            btn_edit.clicked.connect(lambda _=False, a=app: self._open_edit_app(a))
            row.addWidget(btn_edit)

        return card

    def _render_projects(self) -> None:
        self._clear_layout(self.projects_layout)
        if not self.cfg.projects_root:
            empty = QLabel("尚未设置项目根目录，点上方「选目录」即可开启项目雷达")
            empty.setObjectName("Muted")
            self.projects_layout.addWidget(empty)
            self.projects_layout.addStretch()
            return
        if not self._projects:
            empty = QLabel("该目录下未发现子项目文件夹")
            empty.setObjectName("Muted")
            self.projects_layout.addWidget(empty)
            self.projects_layout.addStretch()
            return

        for proj in self._projects:
            card = QFrame()
            card.setObjectName("ProjectCard")
            row = QHBoxLayout(card)
            row.setContentsMargins(11, 8, 11, 8)
            row.setSpacing(8)

            left = QVBoxLayout()
            left.setSpacing(3)
            name_lbl = QLabel(proj.name)
            name_lbl.setStyleSheet("font-weight: 600; color: #E2E8F0; background: transparent;")
            left.addWidget(name_lbl)

            meta = QHBoxLayout()
            meta.setSpacing(5)
            if proj.is_git:
                br = QLabel(proj.branch)
                br.setObjectName("BadgeGit")
                meta.addWidget(br)
                st_lbl = QLabel("干净" if proj.dirty_count == 0 else f"{proj.dirty_count} 处改动")
                st_lbl.setObjectName("BadgeClean" if proj.dirty_count == 0 else "BadgeDirty")
                meta.addWidget(st_lbl)
            else:
                non_git = QLabel("普通目录")
                non_git.setObjectName("BadgeOrder")
                meta.addWidget(non_git)

            if proj.modified_text:
                tm = QLabel(proj.modified_text)
                tm.setObjectName("Muted")
                tm.setStyleSheet("background: transparent;")
                meta.addWidget(tm)
            meta.addStretch()
            left.addLayout(meta)
            row.addLayout(left, 1)

            btn_term = QPushButton("终端")
            btn_term.setObjectName("MiniBtn")
            btn_term.clicked.connect(lambda _=False, p=proj.path: open_in_terminal(p))

            btn_dir = QPushButton("目录")
            btn_dir.setObjectName("MiniBtn")
            btn_dir.clicked.connect(lambda _=False, p=proj.path: open_in_explorer(p))

            btn_go = QPushButton("开工")
            btn_go.setObjectName("MiniBtn")
            btn_go.setToolTip("打开该项目终端并拉起对应开发套件")
            btn_go.clicked.connect(lambda _=False, pr=proj: self._launch_for_project(pr))

            row.addWidget(btn_term)
            row.addWidget(btn_dir)
            row.addWidget(btn_go)
            self.projects_layout.addWidget(card)

        self.projects_layout.addStretch()

    def _trigger_focus_or_start(self, app: AppEntry) -> None:
        if not self.orchestrator.focus_app(app):
            self._trigger_start_one(app)
        else:
            self.status_bar.setText(f"已唤起 {app.name}")

    def _trigger_start_one(self, app: AppEntry) -> None:
        self.status_bar.setText(f"正在启动 {app.name}...")
        self._run_bg(self.orchestrator.start_app, self._on_single_action_done, app)

    def _trigger_stop_one(self, app: AppEntry) -> None:
        self.status_bar.setText(f"正在优雅关闭并清理 {app.name}...")
        self._run_bg(self.orchestrator.stop_app, self._on_single_action_done, app, True)

    def _on_single_action_done(self, result: object) -> None:
        if isinstance(result, tuple) and len(result) == 2:
            self.status_bar.setText(str(result[1]))
        elif isinstance(result, Exception):
            self.status_bar.setText(f"操作失败：{result}")
        self.refresh_apps()

    def trigger_start_profile(self, profile_id: str | None = None) -> None:
        if self._busy:
            return
        pid = profile_id or self.cfg.active_profile
        self._set_busy(True, "正在按顺序一键开工（先 Agent HUD，后各客户端）...")
        self._run_bg(self.orchestrator.start_profile, self._on_batch_done, self.cfg, pid)

    def trigger_stop_profile(self, profile_id: str | None = None) -> None:
        if self._busy:
            return
        pid = profile_id or self.cfg.active_profile
        self._set_busy(True, "正在按逆序优雅收工并清理残留进程树...")
        self._run_bg(self.orchestrator.stop_profile, self._on_batch_done, self.cfg, pid)

    def _on_batch_done(self, result: object) -> None:
        self._set_busy(False)
        if isinstance(result, list) and result:
            self.status_bar.setText(" · ".join(result[-2:]))
        elif isinstance(result, Exception):
            self.status_bar.setText(f"执行异常：{result}")
        else:
            self.status_bar.setText("批量操作完成")
        self.refresh_apps()

    def _pick_projects_root(self) -> None:
        start_dir = self.cfg.projects_root or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "选择项目根目录", start_dir)
        if chosen:
            self.cfg.projects_root = chosen
            save_config(self.cfg)
            self.proj_section_label.setText(f"项目雷达 · {chosen}")
            self.refresh_projects()
            self.status_bar.setText(f"已更新项目雷达目录：{chosen}")

    def _launch_for_project(self, proj: ProjectInfo) -> None:
        open_in_terminal(proj.path)
        pid = self.cfg.project_profiles.get(proj.name) or self.cfg.active_profile
        self.trigger_start_profile(pid)

    def _open_add_app(self) -> None:
        dlg = AppEditDialog(None, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            entry = dlg.build_entry()
            existing_ids = {a.id for a in self.cfg.apps}
            base_id = entry.id
            suffix = 2
            while entry.id in existing_ids:
                entry.id = f"{base_id}-{suffix}"
                suffix += 1
            self.cfg.apps.append(entry)
            prof = self.cfg.get_profile()
            if prof and entry.id not in prof.app_ids:
                prof.app_ids.append(entry.id)
            save_config(self.cfg)
            self.status_bar.setText(f"已添加程序：{entry.name}")
            self.refresh_apps()

    def _open_edit_app(self, app: AppEntry) -> None:
        dlg = AppEditDialog(app, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            if dlg.delete_requested:
                self.cfg.apps = [a for a in self.cfg.apps if a.id != app.id]
                for prof in self.cfg.profiles:
                    prof.app_ids = [aid for aid in prof.app_ids if aid != app.id]
                save_config(self.cfg)
                self.status_bar.setText(f"已移除程序：{app.name}")
            else:
                updated = dlg.build_entry()
                self.cfg.apps = [updated if a.id == app.id else a for a in self.cfg.apps]
                save_config(self.cfg)
                self.status_bar.setText(f"已更新配置：{updated.name}")
            self.refresh_apps()

    # === Tab 2: Skins & Extensions ===

    def _open_extensions_tab(self) -> None:
        self.tabs.setCurrentIndex(1)
        self.show_panel()
        self.refresh_extensions_panel(check_skins=True)

    def refresh_extensions_panel(self, check_skins: bool = False) -> None:
        self._run_bg(detect_client_versions, self._on_client_versions_loaded)
        self._run_bg(scan_extensions, self._on_extensions_scanned, self.cfg)
        if check_skins:
            self.check_skins()

    def _on_client_versions_loaded(self, result: object) -> None:
        if not isinstance(result, dict):
            return
        self._client_versions = result
        changed: list[str] = []
        for cid, cur_ver in result.items():
            prev = self.cfg.last_client_versions.get(cid, "")
            if prev and prev != cur_ver:
                label = "Antigravity" if cid == "antigravity" else "Codex"
                changed.append(f"{label} {prev} → {cur_ver}")

        if not self.cfg.last_client_versions and result:
            self.cfg.last_client_versions = dict(result)
            save_config(self.cfg)

        ver_parts = []
        if "antigravity" in result:
            ver_parts.append(f"Antigravity {result['antigravity']}")
        if "dsh" in result:
            ver_parts.append(f"DSH {result['dsh']}")
        if "chatgpt-codex" in result:
            ver_parts.append(f"Codex {result['chatgpt-codex']}")
        ver_str = " · ".join(ver_parts) if ver_parts else "未检测到客户端版本"

        if changed:
            self.version_banner.setObjectName("BannerWarn")
            self.version_banner.setText(f"⚠ 检测到客户端升级（{'，'.join(changed)}），建议点下方「一键重打失效补丁」")
        else:
            self.version_banner.setObjectName("BannerOk")
            self.version_banner.setText(f"版本哨兵正常 · {ver_str}")
        self.version_banner.style().unpolish(self.version_banner)
        self.version_banner.style().polish(self.version_banner)

    def check_skins(self) -> None:
        self.status_bar.setText("正在体检皮肤补丁状态...")
        self._run_bg(check_all_skin_patches, self._on_skins_checked, self.cfg)

    def _on_skins_checked(self, result: object) -> None:
        if isinstance(result, dict):
            self._skin_statuses = result
            self._render_skins()
            need = sum(1 for s in result.values() if s.state == "needs_repair")
            if need:
                self.status_bar.setText(f"皮肤体检完成：发现 {need} 个补丁已失效，可一键重打")
            else:
                self.status_bar.setText("皮肤体检完成：已检测补丁均正常")

    def _render_skins(self) -> None:
        self._clear_layout(self.skins_layout)
        if not self.cfg.skin_patches:
            empty = QLabel("未检测到已安装的皮肤补丁（如 Theme Canvas / Obsidian Prism）")
            empty.setObjectName("Muted")
            self.skins_layout.addWidget(empty)
            self.skins_layout.addStretch()
            return
        for patch in self.cfg.skin_patches:
            st = self._skin_statuses.get(patch.id)
            card = QFrame()
            card.setObjectName("Card")
            row = QHBoxLayout(card)
            row.setContentsMargins(10, 8, 10, 8)
            row.setSpacing(8)

            state = st.state if st else "manual"
            color = {
                "ok": "#22C55E",
                "needs_repair": "#F59E0B",
                "error": "#EF4444",
                "missing": "#64748B",
                "manual": "#38BDF8",
            }.get(state, "#64748B")

            dot = QLabel("●")
            dot.setStyleSheet(f"color: {color}; font-size: 13px; background: transparent;")
            dot.setFixedWidth(15)
            row.addWidget(dot)

            col = QVBoxLayout()
            col.setSpacing(2)
            name_lbl = QLabel(patch.name)
            name_lbl.setStyleSheet("font-weight: 600; color: #F1F5F9; background: transparent;")
            sub_lbl = QLabel(st.summary if st else patch.notes)
            sub_lbl.setObjectName("Muted")
            sub_lbl.setStyleSheet("background: transparent;")
            col.addWidget(name_lbl)
            col.addWidget(sub_lbl)
            row.addLayout(col, 1)

            btn_repair = QPushButton("重打")
            btn_repair.setObjectName("MiniAccent" if state == "needs_repair" else "MiniBtn")
            btn_repair.clicked.connect(lambda _=False, p=patch: self._trigger_skin_action(p, "repair"))
            row.addWidget(btn_repair)

            if patch.restore_cmd.strip():
                btn_restore = QPushButton("恢复原版")
                btn_restore.setObjectName("MiniBtn")
                btn_restore.clicked.connect(lambda _=False, p=patch: self._trigger_skin_action(p, "restore"))
                row.addWidget(btn_restore)

            self.skins_layout.addWidget(card)
        self.skins_layout.addStretch()

    def _trigger_skin_action(self, patch: SkinPatchEntry, action: str) -> None:
        label = "重打补丁" if action == "repair" else "恢复原版"
        auto_restart = self.auto_restart_skin_chk.isChecked()
        if patch.require_stop_client and auto_restart:
            ans = QMessageBox.question(
                self,
                f"确认{label}",
                f"即将对「{patch.name}」执行{label}。\n"
                "此操作会自动先关闭 Antigravity，执行完成后再重新启动，确认继续吗？",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self.status_bar.setText(f"正在对 {patch.name} 执行{label}...")
        self._run_bg(
            run_skin_patch_action,
            self._on_skin_action_done,
            patch,
            action,
            self.orchestrator,
            self.cfg,
            auto_restart,
        )

    def _trigger_repair_needed_skins(self) -> None:
        targets = [
            p for p in self.cfg.skin_patches
            if p.enabled and self._skin_statuses.get(p.id) and self._skin_statuses[p.id].state == "needs_repair"
        ]
        if not targets:
            targets = [p for p in self.cfg.skin_patches if p.enabled]
            ans = QMessageBox.question(
                self,
                "未检测到失效补丁",
                "当前未检测到已失效的皮肤补丁，是否仍要对所有已启用皮肤强制重打一次？",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        auto_restart = self.auto_restart_skin_chk.isChecked()

        def _batch() -> tuple[bool, str]:
            msgs: list[str] = []
            ok_all = True
            for p in targets:
                ok, msg = run_skin_patch_action(p, "repair", self.orchestrator, self.cfg, auto_restart)
                ok_all = ok_all and ok
                msgs.append(msg)
            return ok_all, " | ".join(msgs)

        self.status_bar.setText("正在批量重打皮肤补丁...")
        self._run_bg(_batch, self._on_skin_action_done)

    def _on_skin_action_done(self, result: object) -> None:
        if isinstance(result, tuple) and len(result) == 2:
            self.status_bar.setText(str(result[1]))
        elif isinstance(result, Exception):
            self.status_bar.setText(f"皮肤补丁操作异常：{result}")
        self.check_skins()
        self._run_bg(detect_client_versions, self._on_client_versions_loaded)

    def _on_extensions_scanned(self, result: object) -> None:
        if isinstance(result, list):
            self._extensions = result
            self._render_extensions()

    def trigger_check_extension_updates(self) -> None:
        if not self._extensions:
            return
        self.btn_check_updates.setEnabled(False)
        self.status_bar.setText("正在并发检查 GitHub 最新版本...")
        self._run_bg(check_extensions_updates, self._on_extension_updates_checked, list(self._extensions))

    def _on_extension_updates_checked(self, result: object) -> None:
        self.btn_check_updates.setEnabled(True)
        if isinstance(result, list):
            self._extensions = result
            self._render_extensions()
            avail = sum(1 for it in result if it.update_state == "update_available")
            if avail:
                self.status_bar.setText(f"检查完成：发现 {avail} 项插件/Skill 有新版本可用")
            else:
                self.status_bar.setText("检查完成：已识别源的插件与 Skill 均为最新版本")
        else:
            self.status_bar.setText(f"检查更新失败：{result}")

    def _render_extensions(self) -> None:
        self._clear_layout(self.ext_layout)
        flt = str(self.ext_filter_combo.currentData() or "all")
        items = [it for it in self._extensions if flt == "all" or it.client == flt]
        if not items:
            lbl = QLabel("当前筛选下未发现插件或 Skill")
            lbl.setObjectName("Muted")
            self.ext_layout.addWidget(lbl)
            self.ext_layout.addStretch()
            return

        items.sort(key=lambda x: (0 if x.update_state == "update_available" else 1, x.client, x.kind, x.name.lower()))

        for item in items:
            card = QFrame()
            card.setObjectName("ProjectCard")
            row = QHBoxLayout(card)
            row.setContentsMargins(10, 8, 10, 8)
            row.setSpacing(7)

            col = QVBoxLayout()
            col.setSpacing(3)

            top = QHBoxLayout()
            top.setSpacing(5)
            name_lbl = QLabel(item.name)
            name_lbl.setStyleSheet("font-weight: 600; color: #E2E8F0; background: transparent;")
            top.addWidget(name_lbl)

            client_label = {
                "antigravity": "AGY",
                "dsh": "DSH",
                "codex": "Codex",
                "claude": "Claude",
            }.get(item.client, item.client)
            tag_text = f"{client_label} " + ("插件" if item.kind == "plugin" else "Skill")
            tag = QLabel(tag_text)
            tag.setObjectName("BadgeGit" if item.client in ("antigravity", "dsh") else "BadgeOrder")
            top.addWidget(tag)

            if item.update_state == "update_available":
                ver_badge = QLabel(f"{item.version or '?'} → {item.latest_version}")
                ver_badge.setObjectName("BadgeClean")
                top.addWidget(ver_badge)
            elif item.version:
                ver_badge = QLabel(f"v{item.version}")
                ver_badge.setObjectName("BadgeOrder")
                top.addWidget(ver_badge)
            top.addStretch()

            sub_parts = []
            if item.repo:
                sub_parts.append(item.repo)
            if item.update_note:
                sub_parts.append(item.update_note)
            sub_lbl = QLabel(" · ".join(sub_parts) if sub_parts else item.path)
            sub_lbl.setObjectName("Muted")
            sub_lbl.setStyleSheet("background: transparent;")

            col.addLayout(top)
            col.addWidget(sub_lbl)
            row.addLayout(col, 1)

            can_auto_update = bool(item.update_cmd or item.is_git or item.repo)
            btn_upd = QPushButton("更新")
            if item.update_state == "update_available":
                btn_upd.setObjectName("MiniAccent")
                btn_upd.setToolTip(f"一键更新到 {item.latest_version}（更新前自动备份旧版）")
            else:
                btn_upd.setObjectName("MiniBtn")
                btn_upd.setToolTip(
                    "立即拉取最新版本并更新（更新前自动备份）"
                    if can_auto_update
                    else "点击配置 GitHub 仓库或更新命令以启用一键更新"
                )
            btn_upd.clicked.connect(lambda _=False, it=item: self._on_click_ext_update(it))
            row.addWidget(btn_upd)

            if item.repo:
                btn_rel = QPushButton("Release")
                btn_rel.setObjectName("MiniBtn")
                url = item.latest_url or f"https://github.com/{item.repo}/releases"
                btn_rel.clicked.connect(lambda _=False, u=url: webbrowser.open(u))
                row.addWidget(btn_rel)

            btn_src = QPushButton("配源")
            btn_src.setObjectName("MiniBtn")
            btn_src.clicked.connect(lambda _=False, it=item: self._open_ext_source_dialog(it))
            row.addWidget(btn_src)

            btn_dir = QPushButton("目录")
            btn_dir.setObjectName("MiniBtn")
            btn_dir.clicked.connect(lambda _=False, p=item.path: open_in_explorer(p))
            row.addWidget(btn_dir)

            self.ext_layout.addWidget(card)
        self.ext_layout.addStretch()

    def _on_click_ext_update(self, item: ExtensionItem) -> None:
        if not (item.update_cmd or item.is_git or item.repo):
            self._open_ext_source_dialog(item)
            return
        self._trigger_ext_update(item)

    def _trigger_ext_update(self, item: ExtensionItem) -> None:
        self.status_bar.setText(f"正在下载并更新 {item.name}（自动备份旧版）...")
        self._run_bg(run_extension_update, self._on_ext_update_done, item)

    def trigger_update_all_extensions(self) -> None:
        targets = [it for it in self._extensions if it.update_state == "update_available" and (it.repo or it.is_git or it.update_cmd)]
        if not targets:
            QMessageBox.information(
                self,
                "一键更新全部",
                "当前没有待更新的项。请先点击「检查更新」扫描 GitHub 最新版本。",
            )
            return
        summary_lines = [f"- {t.name}: {t.version or '?'} → {t.latest_version or '最新'}" for t in targets]
        ans = QMessageBox.question(
            self,
            "确认一键更新全部",
            "即将自动备份并更新以下插件 / Skill：\n\n" + "\n".join(summary_lines) + "\n\n确认继续吗？",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        self.btn_update_all_ext.setEnabled(False)
        self.status_bar.setText(f"正在批量更新 {len(targets)} 项插件 / Skill...")

        def _batch() -> tuple[bool, str]:
            ok_cnt = 0
            fail_msgs: list[str] = []
            for t in targets:
                ok, msg = run_extension_update(t)
                if ok:
                    ok_cnt += 1
                else:
                    fail_msgs.append(msg)
            if fail_msgs:
                return False, f"批量更新完成：成功 {ok_cnt}/{len(targets)}；失败：{fail_msgs[0]}"
            return True, f"批量更新全部成功（共 {ok_cnt} 项），旧版已自动备份"

        self._run_bg(_batch, self._on_batch_ext_update_done)

    def _on_batch_ext_update_done(self, result: object) -> None:
        self.btn_update_all_ext.setEnabled(True)
        self._on_ext_update_done(result)

    def _on_ext_update_done(self, result: object) -> None:
        if isinstance(result, tuple) and len(result) == 2:
            self.status_bar.setText(str(result[1]))
        elif isinstance(result, Exception):
            self.status_bar.setText(f"更新失败：{result}")
        self.refresh_extensions_panel(check_skins=False)

    def _open_ext_source_dialog(self, item: ExtensionItem) -> None:
        dlg = ExtensionSourceDialog(item, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            ov = dlg.get_override()
            if ov.repo or ov.update_cmd:
                self.cfg.extension_overrides[item.key] = ov
            else:
                self.cfg.extension_overrides.pop(item.key, None)
            save_config(self.cfg)
            self.status_bar.setText(f"已保存 {item.name} 的更新源配置")
            self.refresh_extensions_panel(check_skins=False)


def _notify_running_instance(port: int, command: str) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.6) as sock:
            sock.sendall(command.encode("utf-8"))
        return True
    except OSError:
        return False


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    cfg = load_config()

    ipc_cmd = "SHOW"
    if "--launch" in args:
        ipc_cmd = "LAUNCH"
    elif "--stop" in args:
        ipc_cmd = "STOP"

    if _notify_running_instance(cfg.ipc_port, ipc_cmd):
        return 0

    qt_app = QApplication(sys.argv)
    qt_app.setQuitOnLastWindowClosed(False)
    qt_app.setStyleSheet(DARK_QSS)

    icon_path = ensure_icon()
    icon = QIcon(str(icon_path))
    qt_app.setWindowIcon(icon)

    win = DevDockWindow(cfg, icon)
    if "--minimized" not in args:
        win.show_panel()

    if ipc_cmd == "LAUNCH":
        QTimer.singleShot(350, win.trigger_start_profile)
    elif ipc_cmd == "STOP":
        QTimer.singleShot(350, win.trigger_stop_profile)

    return qt_app.exec()
