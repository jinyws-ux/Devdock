from __future__ import annotations

import os
import shutil
from pathlib import Path

from .win32_proc import list_installed_start_apps, resolve_lnk_target


def _find_shortcut_exe(keywords: tuple[str, ...]) -> Path | None:
    home = Path.home()
    search_dirs = [
        home / "Desktop",
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    ]
    for folder in search_dirs:
        if not folder.exists():
            continue
        try:
            for lnk in folder.rglob("*.lnk"):
                name_l = lnk.stem.lower()
                if any(kw in name_l for kw in keywords):
                    target, _args, _cwd = resolve_lnk_target(str(lnk))
                    if target and Path(target).exists() and target.lower().endswith(".exe"):
                        return Path(target)
        except Exception:
            continue
    return None


def discover_antigravity_exe() -> Path | None:
    local_app = Path(os.environ.get("LOCALAPPDATA", ""))
    candidates = [
        local_app / "Programs" / "antigravity" / "Antigravity.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Antigravity" / "Antigravity.exe",
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    return _find_shortcut_exe(("antigravity",))


def discover_dsh_target() -> tuple[str, str, str]:
    """Return (type, target, cwd) for DeepSeek Harness desktop app or CLI, or ('', '', '')."""
    # 1. Try Start Menu / Desktop shortcut for DeepSeek Harness desktop app
    exe = _find_shortcut_exe(("deepseek harness", "deepseek-harness", "dsh"))
    if exe:
        return "exe", str(exe), str(exe.parent)

    # 2. Try MSIX / StartApps
    for name, app_id in list_installed_start_apps():
        nl = name.lower()
        if "deepseek" in nl and ("harness" in nl or "dsh" in nl):
            return "msix", app_id, ""

    # 3. Fallback to dsh CLI in PATH
    dsh_bin = shutil.which("dsh")
    if dsh_bin:
        return "cli_service", f'"{dsh_bin}" web', str(Path(dsh_bin).parent)

    return "", "", ""


def discover_codex_aumid() -> str:
    for name, app_id in list_installed_start_apps():
        if app_id.startswith("OpenAI.Codex") or name.lower() in ("chatgpt", "codex"):
            if "OpenAI" in app_id:
                return app_id
    return ""


def discover_agent_hud_exe() -> Path | None:
    return _find_shortcut_exe(("agent hud", "agent-hud"))
