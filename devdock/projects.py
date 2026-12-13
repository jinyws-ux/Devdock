from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .win32_proc import CREATE_NO_WINDOW


@dataclass
class ProjectInfo:
    name: str
    path: str
    is_git: bool
    branch: str
    dirty_count: int
    modified_text: str


def _run_git(repo_path: Path, args: list[str]) -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_path), *args],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=3,
        )
        return out.strip()
    except Exception:
        return None


def scan_projects(root_dir: str) -> list[ProjectInfo]:
    root = Path(root_dir)
    if not root.exists() or not root.is_dir():
        return []

    projects: list[ProjectInfo] = []
    for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name.startswith("."):
            continue

        is_git = (child / ".git").exists()
        branch = ""
        dirty_count = 0
        if is_git:
            branch = _run_git(child, ["rev-parse", "--abbrev-ref", "HEAD"]) or "detached"
            status_out = _run_git(child, ["status", "--porcelain"])
            if status_out:
                dirty_count = len([line for line in status_out.splitlines() if line.strip()])

        try:
            mtime = datetime.fromtimestamp(child.stat().st_mtime)
            mod_text = mtime.strftime("%m-%d %H:%M")
        except Exception:
            mod_text = ""

        projects.append(
            ProjectInfo(
                name=child.name,
                path=str(child),
                is_git=is_git,
                branch=branch,
                dirty_count=dirty_count,
                modified_text=mod_text,
            )
        )
    return projects


def open_in_explorer(path: str) -> None:
    subprocess.Popen(["explorer.exe", path], close_fds=True)


def open_in_terminal(path: str) -> None:
    wt_exe = shutil.which("wt")
    if wt_exe:
        subprocess.Popen([wt_exe, "-d", path], close_fds=True)
    else:
        subprocess.Popen(
            ["powershell.exe", "-NoExit", "-Command", f"Set-Location -LiteralPath '{path}'"],
            close_fds=True,
        )
