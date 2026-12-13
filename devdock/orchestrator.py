from __future__ import annotations

import os
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import AppEntry, DevDockConfig
from .win32_proc import (
    CREATE_NO_WINDOW,
    ProcInfo,
    expand_descendants,
    focus_pids,
    get_top_windows_by_pid,
    send_wm_close,
    snapshot_processes,
    terminate_pid,
)

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200


@dataclass
class AppStatus:
    app_id: str
    state: str  # "unconfigured" | "running" | "background" | "stopped"
    primary_pids: list[int]
    tree_pids: list[int]
    visible_window_count: int
    memory_mb: float
    detail: str


class SuiteOrchestrator:
    def __init__(self) -> None:
        self._tracked_cli_pids: dict[str, set[int]] = {}

    def _match_primary_pids(
        self,
        app: AppEntry,
        procs: dict[int, ProcInfo],
        include_ignored_parents: bool = False,
    ) -> set[int]:
        if not app.is_configured:
            return set()

        exclude = {n.lower() for n in app.exclude_names}
        ignore_parents = set() if include_ignored_parents else {n.lower() for n in app.ignore_parent_names}
        match_paths = [p.lower() for p in app.match_paths if p.strip()]
        match_names = {n.lower() for n in app.match_names if n.strip()}

        # Default fallback matcher from exe target if user didn't fill match_paths/names
        if not match_paths and not match_names and app.type == "exe" and app.target:
            target_path = Path(app.target)
            match_paths = [str(target_path.parent).lower()]
            match_names = {target_path.name.lower()}

        matched: set[int] = set()

        # Always include live PIDs directly launched by DevDock for cli_service
        for pid in list(self._tracked_cli_pids.get(app.id, set())):
            if pid in procs:
                matched.add(pid)
            else:
                self._tracked_cli_pids.get(app.id, set()).discard(pid)

        for pid, info in procs.items():
            name_l = info.name.lower()
            if name_l in exclude:
                continue

            path_l = info.exe_path.lower()
            path_hit = any(mp in path_l for mp in match_paths) if (match_paths and path_l) else False
            name_hit = name_l in match_names if match_names else False

            # If both match_paths and match_names are configured, require path hit when exe_path is readable
            if match_paths and match_names:
                is_hit = path_hit and name_hit if path_l else name_hit
            elif match_paths:
                is_hit = path_hit
            else:
                is_hit = name_hit

            if not is_hit:
                continue

            if ignore_parents:
                cur_ppid = info.ppid
                ignored = False
                for _ in range(10):
                    parent = procs.get(cur_ppid)
                    if not parent:
                        break
                    if parent.name.lower() in ignore_parents:
                        ignored = True
                        break
                    if parent.ppid == cur_ppid:
                        break
                    cur_ppid = parent.ppid
                if ignored:
                    continue

            matched.add(pid)

        return matched

    def inspect_all(self, apps: list[AppEntry]) -> dict[str, AppStatus]:
        procs = snapshot_processes()
        visible_map, all_map = get_top_windows_by_pid()
        can_detect_windows = bool(all_map)
        return {app.id: self._inspect_one(app, procs, visible_map, can_detect_windows) for app in apps}

    def inspect_one(self, app: AppEntry) -> AppStatus:
        procs = snapshot_processes()
        visible_map, all_map = get_top_windows_by_pid()
        return self._inspect_one(app, procs, visible_map, bool(all_map))

    def _inspect_one(
        self,
        app: AppEntry,
        procs: dict[int, ProcInfo],
        visible_map: dict[int, list[int]],
        can_detect_windows: bool = True,
    ) -> AppStatus:
        if not app.is_configured:
            return AppStatus(
                app_id=app.id,
                state="unconfigured",
                primary_pids=[],
                tree_pids=[],
                visible_window_count=0,
                memory_mb=0.0,
                detail="未配置路径",
            )

        primary = self._match_primary_pids(app, procs, include_ignored_parents=False)
        exclude = {n.lower() for n in app.exclude_names}
        tree_pids = expand_descendants(primary, procs, exclude) if primary else []

        if not tree_pids:
            return AppStatus(
                app_id=app.id,
                state="stopped",
                primary_pids=[],
                tree_pids=[],
                visible_window_count=0,
                memory_mb=0.0,
                detail="已停止",
            )

        vis_count = sum(len(visible_map.get(pid, [])) for pid in tree_pids)
        mem_mb = sum(procs[pid].memory_mb for pid in tree_pids if pid in procs)

        if vis_count > 0 or app.headless_ok or not can_detect_windows:
            state = "running"
            detail = f"运行中 · {len(tree_pids)} 进程 · {mem_mb:.0f} MB"
        else:
            state = "background"
            detail = f"后台驻留/残留 · {len(tree_pids)} 进程 · {mem_mb:.0f} MB"

        return AppStatus(
            app_id=app.id,
            state=state,
            primary_pids=sorted(primary),
            tree_pids=tree_pids,
            visible_window_count=vis_count,
            memory_mb=mem_mb,
            detail=detail,
        )

    def focus_app(self, app: AppEntry) -> bool:
        status = self.inspect_one(app)
        if not status.tree_pids:
            return False
        return focus_pids(set(status.tree_pids))

    def start_app(self, app: AppEntry) -> tuple[bool, str]:
        if not app.is_configured:
            return False, f"{app.name} 尚未配置路径"

        status = self.inspect_one(app)
        if status.state == "running":
            focus_pids(set(status.tree_pids))
            return True, f"{app.name} 已在运行，已尝试唤起窗口"

        try:
            if app.type == "msix":
                subprocess.Popen(
                    ["explorer.exe", f"shell:AppsFolder\\{app.target}"],
                    creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
                    close_fds=True,
                )
                return True, f"已通过 MSIX 启动 {app.name}"

            if app.type == "cli_service":
                cmd = shlex.split(app.target, posix=False) + list(app.args)
                cwd = app.cwd if (app.cwd and Path(app.cwd).exists()) else None
                proc = subprocess.Popen(
                    cmd,
                    cwd=cwd,
                    creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
                    close_fds=True,
                )
                self._tracked_cli_pids.setdefault(app.id, set()).add(proc.pid)
                return True, f"已后台启动服务 {app.name} (PID {proc.pid})"

            # Default: "exe"
            exe_path = Path(app.target)
            if not exe_path.exists():
                return False, f"找不到程序文件：{app.target}"
            cwd = app.cwd if (app.cwd and Path(app.cwd).exists()) else str(exe_path.parent)
            subprocess.Popen(
                [str(exe_path), *app.args],
                cwd=cwd,
                creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
                close_fds=True,
            )
            return True, f"已启动 {app.name}"
        except Exception as exc:
            return False, f"启动 {app.name} 失败：{exc}"

    def stop_app(self, app: AppEntry, sweep_all_matches: bool = False) -> tuple[bool, str]:
        """Three-stage shutdown: WM_CLOSE -> graceful wait -> targeted process-tree cleanup."""
        if not app.is_configured:
            return True, f"{app.name} 未配置，跳过"

        procs = snapshot_processes()
        primary = self._match_primary_pids(app, procs, include_ignored_parents=sweep_all_matches)
        exclude = {n.lower() for n in app.exclude_names}
        tree_pids = expand_descendants(primary, procs, exclude) if primary else []

        if not tree_pids:
            return True, f"{app.name} 未在运行"

        # Stage 1: Graceful WM_CLOSE to windows
        send_wm_close(set(tree_pids))

        # Stage 2: Wait for clean self-exit
        deadline = time.monotonic() + max(0.5, float(app.graceful_timeout_sec))
        while time.monotonic() < deadline:
            time.sleep(0.35)
            procs = snapshot_processes()
            primary = self._match_primary_pids(app, procs, include_ignored_parents=sweep_all_matches)
            tree_pids = expand_descendants(primary, procs, exclude) if primary else []
            if not tree_pids:
                return True, f"{app.name} 已优雅退出"

        # Stage 3: Targeted process-tree cleanup (deepest child first)
        killed = 0
        for pid in tree_pids:
            if terminate_pid(pid):
                killed += 1

        time.sleep(0.35)
        procs = snapshot_processes()
        remaining = self._match_primary_pids(app, procs, include_ignored_parents=sweep_all_matches)
        self._tracked_cli_pids.pop(app.id, None)

        if remaining:
            return False, f"{app.name} 仍有 {len(remaining)} 个受保护/高权限进程未退出"
        return True, f"{app.name} 已彻底清理（终止 {killed} 个残留进程）"

    def start_profile(
        self,
        cfg: DevDockConfig,
        profile_id: str | None = None,
        on_log: Callable[[str], None] | None = None,
    ) -> list[str]:
        apps = [a for a in cfg.get_profile_apps(profile_id) if a.enabled and a.is_configured]
        apps.sort(key=lambda a: (a.start_order, a.name.lower()))
        logs: list[str] = []

        for app in apps:
            _, msg = self.start_app(app)
            logs.append(msg)
            if on_log:
                on_log(msg)
            if app.start_delay_sec > 0:
                time.sleep(app.start_delay_sec)
        return logs

    def stop_profile(
        self,
        cfg: DevDockConfig,
        profile_id: str | None = None,
        on_log: Callable[[str], None] | None = None,
    ) -> list[str]:
        apps = [a for a in cfg.get_profile_apps(profile_id) if a.is_configured]
        # Strict reverse order: stop clients first so MCP bridges exit cleanly, then stop Agent HUD last
        apps.sort(key=lambda a: (-a.start_order, a.name.lower()))
        logs: list[str] = []

        min_order = min((a.start_order for a in apps), default=0)
        for app in apps:
            # For lowest-order infrastructure (e.g. Agent HUD), sweep any leftover orphan bridges too
            sweep = app.start_order == min_order
            _, msg = self.stop_app(app, sweep_all_matches=sweep)
            logs.append(msg)
            if on_log:
                on_log(msg)
        return logs
