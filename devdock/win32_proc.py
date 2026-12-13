from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import subprocess
from dataclasses import dataclass

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_TERMINATE = 0x0001
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

WM_CLOSE = 0x0010
SW_RESTORE = 9
SW_SHOW = 5
CREATE_NO_WINDOW = 0x08000000


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD),
        ("PageFaultCount", wt.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE
kernel32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wt.BOOL
kernel32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wt.BOOL
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL
kernel32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
kernel32.TerminateProcess.restype = wt.BOOL

psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wt.DWORD]
psapi.GetProcessMemoryInfo.restype = wt.BOOL

WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL
user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL


@dataclass
class ProcInfo:
    pid: int
    ppid: int
    name: str
    exe_path: str
    memory_mb: float


def _query_process_details(pid: int) -> tuple[str, float]:
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return "", 0.0
    try:
        buf_size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        exe_path = ""
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(buf_size)):
            exe_path = buf.value

        mem_mb = 0.0
        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
            mem_mb = pmc.WorkingSetSize / (1024.0 * 1024.0)
        return exe_path, mem_mb
    finally:
        kernel32.CloseHandle(handle)


def snapshot_processes() -> dict[int, ProcInfo]:
    """Fast native Win32 snapshot of all running processes."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        return {}
    result: dict[int, ProcInfo] = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            pid = int(entry.th32ProcessID)
            ppid = int(entry.th32ParentProcessID)
            name = entry.szExeFile
            exe_path, mem_mb = _query_process_details(pid)
            result[pid] = ProcInfo(
                pid=pid,
                ppid=ppid,
                name=name,
                exe_path=exe_path,
                memory_mb=mem_mb,
            )
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return result


def get_top_windows_by_pid() -> tuple[dict[int, list[int]], dict[int, list[int]]]:
    """Return (visible_titled_windows_by_pid, all_top_windows_by_pid)."""
    visible_map: dict[int, list[int]] = {}
    all_map: dict[int, list[int]] = {}

    @WNDENUMPROC
    def _cb(hwnd: int, _lparam: int) -> bool:
        pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        p = int(pid.value)
        if p <= 0:
            return True
        all_map.setdefault(p, []).append(hwnd)
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            visible_map.setdefault(p, []).append(hwnd)
        return True

    user32.EnumWindows(_cb, 0)
    return visible_map, all_map


def expand_descendants(
    root_pids: set[int],
    procs: dict[int, ProcInfo],
    exclude_names_lower: set[str] | None = None,
) -> list[int]:
    """Collect root_pids and all descendants, ordered deepest-child-first for clean termination."""
    exclude = exclude_names_lower or set()
    children_map: dict[int, list[int]] = {}
    for p in procs.values():
        children_map.setdefault(p.ppid, []).append(p.pid)

    visited: set[int] = set()
    ordered: list[int] = []

    def _dfs(pid: int) -> None:
        if pid in visited or pid not in procs:
            return
        if procs[pid].name.lower() in exclude:
            return
        visited.add(pid)
        for child in children_map.get(pid, []):
            _dfs(child)
        ordered.append(pid)

    for rpid in sorted(root_pids):
        _dfs(rpid)
    return ordered


def focus_pids(pids: set[int]) -> bool:
    visible_map, _ = get_top_windows_by_pid()
    for pid in pids:
        hwnds = visible_map.get(pid)
        if hwnds:
            hwnd = hwnds[0]
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            else:
                user32.ShowWindow(hwnd, SW_SHOW)
            user32.SetForegroundWindow(hwnd)
            return True
    return False


def send_wm_close(pids: set[int]) -> int:
    visible_map, all_map = get_top_windows_by_pid()
    sent = 0
    for pid in pids:
        hwnds = visible_map.get(pid) or all_map.get(pid) or []
        for hwnd in hwnds:
            if user32.PostMessageW(hwnd, WM_CLOSE, 0, 0):
                sent += 1
    return sent


def terminate_pid(pid: int) -> bool:
    handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not handle:
        return False
    try:
        return bool(kernel32.TerminateProcess(handle, 1))
    finally:
        kernel32.CloseHandle(handle)


def resolve_lnk_target(lnk_path: str) -> tuple[str, str, str]:
    """Resolve a .lnk shortcut to (target_path, arguments, working_dir)."""
    escaped = lnk_path.replace("'", "''")
    cmd = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut('{escaped}'); "
        "@{TargetPath=$s.TargetPath; Arguments=$s.Arguments; WorkingDirectory=$s.WorkingDirectory} | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", cmd],
            encoding="utf-8",
            errors="ignore",
            creationflags=CREATE_NO_WINDOW,
            timeout=5,
        ).strip()
        if not out:
            return "", "", ""
        data = json.loads(out)
        return (
            str(data.get("TargetPath") or ""),
            str(data.get("Arguments") or ""),
            str(data.get("WorkingDirectory") or ""),
        )
    except Exception:
        return "", "", ""


def list_installed_start_apps() -> list[tuple[str, str]]:
    """Return sorted list of (Name, AppID) from Windows StartApps (MSIX / desktop shortcuts)."""
    cmd = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Get-StartApps | Sort-Object Name | ConvertTo-Json -Compress"
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", cmd],
            encoding="utf-8",
            errors="ignore",
            creationflags=CREATE_NO_WINDOW,
            timeout=8,
        ).strip()
        if not out:
            return []
        raw = json.loads(out)
        if isinstance(raw, dict):
            raw = [raw]
        items: list[tuple[str, str]] = []
        for row in raw:
            name = str(row.get("Name") or "").strip()
            app_id = str(row.get("AppID") or "").strip()
            if name and app_id:
                items.append((name, app_id))
        return items
    except Exception:
        return []
