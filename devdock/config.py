from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = APP_ROOT / "suites.json"


@dataclass
class AppEntry:
    id: str
    name: str
    type: str = "exe"  # "exe" | "msix" | "cli_service"
    target: str = ""  # exe path, MSIX AUMID, or command string
    args: list[str] = field(default_factory=list)
    cwd: str = ""
    start_order: int = 20
    start_delay_sec: float = 0.0
    graceful_timeout_sec: float = 4.0
    match_paths: list[str] = field(default_factory=list)
    match_names: list[str] = field(default_factory=list)
    exclude_names: list[str] = field(default_factory=list)
    ignore_parent_names: list[str] = field(default_factory=list)
    headless_ok: bool = False
    enabled: bool = True
    notes: str = ""

    @property
    def is_configured(self) -> bool:
        if not self.target.strip():
            return False
        if self.type == "exe":
            return Path(self.target).exists()
        return True

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppEntry":
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "未命名应用")),
            type=str(data.get("type", "exe")),
            target=str(data.get("target", "")),
            args=list(data.get("args", [])),
            cwd=str(data.get("cwd", "")),
            start_order=int(data.get("start_order", 20)),
            start_delay_sec=float(data.get("start_delay_sec", 0.0)),
            graceful_timeout_sec=float(data.get("graceful_timeout_sec", 4.0)),
            match_paths=list(data.get("match_paths", [])),
            match_names=list(data.get("match_names", [])),
            exclude_names=list(data.get("exclude_names", [])),
            ignore_parent_names=list(data.get("ignore_parent_names", [])),
            headless_ok=bool(data.get("headless_ok", False)),
            enabled=bool(data.get("enabled", True)),
            notes=str(data.get("notes", "")),
        )


@dataclass
class ProfileEntry:
    id: str
    name: str
    app_ids: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProfileEntry":
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "默认套件")),
            app_ids=list(data.get("app_ids", [])),
        )


@dataclass
class SkinPatchEntry:
    id: str
    name: str
    client_app_id: str = "antigravity"
    check_cmd: str = ""
    repair_cmd: str = ""
    restore_cmd: str = ""
    cwd: str = ""
    require_stop_client: bool = True
    healthy_markers: list[str] = field(default_factory=list)
    enabled: bool = True
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SkinPatchEntry":
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "未命名皮肤补丁")),
            client_app_id=str(data.get("client_app_id", "antigravity")),
            check_cmd=str(data.get("check_cmd", "")),
            repair_cmd=str(data.get("repair_cmd", "")),
            restore_cmd=str(data.get("restore_cmd", "")),
            cwd=str(data.get("cwd", "")),
            require_stop_client=bool(data.get("require_stop_client", True)),
            healthy_markers=list(data.get("healthy_markers", [])),
            enabled=bool(data.get("enabled", True)),
            notes=str(data.get("notes", "")),
        )


@dataclass
class ExtensionOverride:
    repo: str = ""  # owner/repo
    update_cmd: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExtensionOverride":
        return cls(
            repo=str(data.get("repo", "")),
            update_cmd=str(data.get("update_cmd", "")),
        )


@dataclass
class DevDockConfig:
    projects_root: str = ""
    active_profile: str = "default"
    ipc_port: int = 47821
    project_profiles: dict[str, str] = field(default_factory=dict)
    profiles: list[ProfileEntry] = field(default_factory=list)
    apps: list[AppEntry] = field(default_factory=list)
    last_client_versions: dict[str, str] = field(default_factory=dict)
    skin_patches: list[SkinPatchEntry] = field(default_factory=list)
    extension_overrides: dict[str, ExtensionOverride] = field(default_factory=dict)

    def get_profile(self, profile_id: str | None = None) -> ProfileEntry | None:
        pid = profile_id or self.active_profile
        for p in self.profiles:
            if p.id == pid:
                return p
        return self.profiles[0] if self.profiles else None

    def get_app(self, app_id: str) -> AppEntry | None:
        for app in self.apps:
            if app.id == app_id:
                return app
        return None

    def get_profile_apps(self, profile_id: str | None = None) -> list[AppEntry]:
        prof = self.get_profile(profile_id)
        if not prof:
            return list(self.apps)
        by_id = {a.id: a for a in self.apps}
        return [by_id[aid] for aid in prof.app_ids if aid in by_id]

    def to_dict(self) -> dict[str, Any]:
        return {
            "projects_root": self.projects_root,
            "active_profile": self.active_profile,
            "ipc_port": self.ipc_port,
            "project_profiles": self.project_profiles,
            "profiles": [asdict(p) for p in self.profiles],
            "apps": [asdict(a) for a in self.apps],
            "last_client_versions": self.last_client_versions,
            "skin_patches": [asdict(s) for s in self.skin_patches],
            "extension_overrides": {k: asdict(v) for k, v in self.extension_overrides.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DevDockConfig":
        raw_patches = data.get("skin_patches")
        patches = (
            [SkinPatchEntry.from_dict(s) for s in raw_patches]
            if raw_patches is not None
            else build_default_skin_patches()
        )
        raw_overrides = data.get("extension_overrides") or {}
        return cls(
            projects_root=str(data.get("projects_root", "")),
            active_profile=str(data.get("active_profile", "default")),
            ipc_port=int(data.get("ipc_port", 47821)),
            project_profiles=dict(data.get("project_profiles", {})),
            profiles=[ProfileEntry.from_dict(p) for p in data.get("profiles", [])],
            apps=[AppEntry.from_dict(a) for a in data.get("apps", [])],
            last_client_versions=dict(data.get("last_client_versions", {})),
            skin_patches=patches,
            extension_overrides={
                str(k): ExtensionOverride.from_dict(v)
                for k, v in raw_overrides.items()
                if isinstance(v, dict)
            },
        )


def build_default_skin_patches() -> list[SkinPatchEntry]:
    home = Path.home()
    patches: list[SkinPatchEntry] = []

    theme_script = home / ".gemini" / "antigravity" / "custom_theme" / "injector" / "patch_asar_stable.py"
    if theme_script.exists():
        patches.append(
            SkinPatchEntry(
                id="theme-canvas",
                name="Theme Canvas（三主题隔离皮肤 + 汉化）",
                client_app_id="antigravity",
                check_cmd=f'python "{theme_script}" --check',
                repair_cmd=f'python "{theme_script}" --ensure',
                restore_cmd=f'python "{theme_script}" --restore',
                cwd=str(theme_script.parent),
                require_stop_client=True,
                healthy_markers=["attach hook v2   : True", "theme main blob  : True"],
                enabled=True,
                notes="Antigravity 升级覆写 app.asar 后，一键关闭客户端并无损重注",
            )
        )

    plugins_root = home / ".gemini" / "config" / "plugins"

    meme_dir = plugins_root / "agy-meme"
    meme_script = meme_dir / "scripts" / "desktop.py"
    if meme_script.exists():
        patches.append(
            SkinPatchEntry(
                id="agy-meme-desktop",
                name="agy-meme（猫头表情底栏补丁）",
                client_app_id="antigravity",
                check_cmd=f'python -B -X utf8 "{meme_script}" check-status',
                repair_cmd=f'python -B -X utf8 "{meme_script}" install',
                restore_cmd=f'python -B -X utf8 "{meme_script}" uninstall',
                cwd=str(meme_dir),
                require_stop_client=True,
                healthy_markers=[],
                enabled=True,
                notes="Antigravity 升级后若猫头底栏消失，自动关停客户端重打 install-desktop 并重启",
            )
        )

    prism_dir = plugins_root / "obsidian-prism"
    capsule_dir = plugins_root / "agy-capsule"
    if prism_dir.exists() or capsule_dir.exists():
        patches.append(
            SkinPatchEntry(
                id="obsidian-prism",
                name="Antigravity CDP 皮肤与胶囊守卫（Obsidian Prism / agy-capsule）",
                client_app_id="antigravity",
                check_cmd="",
                repair_cmd="",
                restore_cmd="node remove.js" if (prism_dir / "remove.js").exists() else "",
                cwd=str(prism_dir if prism_dir.exists() else capsule_dir),
                require_stop_client=True,
                healthy_markers=[],
                enabled=True,
                notes="检测 Antigravity 是否携带 --remote-debugging-port 启动；缺失时自动带参重启恢复壁纸与胶囊",
            )
        )

    return patches


def build_default_config() -> DevDockConfig:
    from .discovery import (
        discover_agent_hud_exe,
        discover_antigravity_exe,
        discover_codex_aumid,
        discover_dsh_target,
    )

    apps: list[AppEntry] = []

    hud_exe = discover_agent_hud_exe()
    if hud_exe:
        apps.append(
            AppEntry(
                id="agent-hud",
                name="Agent HUD",
                type="exe",
                target=str(hud_exe),
                cwd=str(hud_exe.parent),
                start_order=10,
                start_delay_sec=1.5,
                graceful_timeout_sec=3.0,
                match_paths=[str(hud_exe.parent)],
                match_names=[hud_exe.name, "agent-hud-mcp.exe", "agent-hud-engine.exe"],
                ignore_parent_names=["codex.exe", "language_server.exe"],
                headless_ok=True,
                enabled=True,
                notes="优先启动、最后关闭；自动忽略客户端 MCP 桥接子进程",
            )
        )

    agy_exe = discover_antigravity_exe()
    apps.append(
        AppEntry(
            id="antigravity",
            name="Antigravity",
            type="exe",
            target=str(agy_exe) if agy_exe else "",
            args=["--remote-debugging-port=0"],
            cwd=str(agy_exe.parent) if agy_exe else "",
            start_order=20,
            start_delay_sec=0.5,
            graceful_timeout_sec=5.0,
            match_paths=[str(agy_exe.parent)] if agy_exe else [],
            match_names=["Antigravity.exe", "language_server.exe"],
            headless_ok=False,
            enabled=True,
            notes="Google Antigravity 桌面客户端（自动携带 --remote-debugging-port=0）",
        )
    )

    dsh_type, dsh_target, dsh_cwd = discover_dsh_target()
    apps.append(
        AppEntry(
            id="dsh",
            name="DeepSeek Harness (DSH)",
            type=dsh_type or "exe",
            target=dsh_target,
            cwd=dsh_cwd,
            start_order=20,
            start_delay_sec=0.5,
            graceful_timeout_sec=4.0,
            match_paths=[dsh_cwd] if (dsh_type == "exe" and dsh_cwd) else [],
            match_names=[Path(dsh_target).name] if (dsh_type == "exe" and dsh_target) else [],
            headless_ok=(dsh_type == "cli_service"),
            enabled=True,
            notes="DeepSeek Harness 客户端或 CLI 服务；未自动识别时可点右侧「配置」指定路径",
        )
    )

    codex_aumid = discover_codex_aumid()
    if codex_aumid:
        apps.append(
            AppEntry(
                id="chatgpt-codex",
                name="ChatGPT / Codex",
                type="msix",
                target=codex_aumid,
                start_order=20,
                start_delay_sec=0.5,
                graceful_timeout_sec=5.0,
                match_paths=[r"\WindowsApps\OpenAI.Codex"],
                match_names=[
                    "ChatGPT.exe",
                    "codex.exe",
                    "codex-code-mode-host.exe",
                    "codex-computer-use-swift.exe",
                ],
                exclude_names=["codex-windows-sandbox-service.exe"],
                headless_ok=False,
                enabled=True,
                notes="MSIX 打包应用，通过 AUMID 启动（免疫商店版本升级）",
            )
        )

    return DevDockConfig(
        projects_root="",
        active_profile="default",
        ipc_port=47821,
        project_profiles={},
        profiles=[
            ProfileEntry(
                id="default",
                name="默认 AI 开发套件",
                app_ids=[a.id for a in apps],
            ),
        ],
        apps=apps,
        skin_patches=build_default_skin_patches(),
    )


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> DevDockConfig:
    if not path.exists():
        cfg = build_default_config()
        save_config(cfg, path)
        return cfg
    raw = json.loads(path.read_text(encoding="utf-8"))
    return DevDockConfig.from_dict(raw)


def save_config(cfg: DevDockConfig, path: Path = DEFAULT_CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
