from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import DevDockConfig, SkinPatchEntry, save_config
from .orchestrator import SuiteOrchestrator
from .win32_proc import CREATE_NO_WINDOW

GITHUB_REPO_RE = re.compile(r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?(?:[#/?].*)?$")


@dataclass
class SkinPatchStatus:
    patch_id: str
    state: str  # "ok" | "needs_repair" | "missing" | "manual" | "error"
    summary: str
    detail: str


@dataclass
class ExtensionItem:
    key: str  # unique key: "<client>:<kind>:<dir_name>"
    client: str  # "antigravity" | "codex"
    kind: str  # "plugin" | "skill"
    name: str
    path: str
    version: str
    repo: str  # "owner/repo" or ""
    is_git: bool
    update_cmd: str
    latest_version: str = ""
    latest_url: str = ""
    update_state: str = "unchecked"  # "unchecked" | "up_to_date" | "update_available" | "no_source" | "error"
    update_note: str = ""


def _parse_version_tuple(ver: str) -> tuple[int, ...]:
    cleaned = ver.strip().lstrip("vV")
    nums = [int(x) for x in re.findall(r"\d+", cleaned)]
    return tuple(nums) if nums else (0,)


def _is_newer_version(latest: str, current: str) -> bool:
    if not latest:
        return False
    if not current:
        return True
    lt = _parse_version_tuple(latest)
    ct = _parse_version_tuple(current)
    max_len = max(len(lt), len(ct))
    lt_pad = lt + (0,) * (max_len - len(lt))
    ct_pad = ct + (0,) * (max_len - len(ct))
    return lt_pad > ct_pad


def extract_github_repo(raw: object) -> str:
    if isinstance(raw, dict):
        raw = raw.get("url") or raw.get("repo") or ""
    text = str(raw or "").strip()
    if not text:
        return ""
    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", text):
        return text
    m = GITHUB_REPO_RE.search(text)
    return m.group(1) if m else ""


def detect_client_versions() -> dict[str, str]:
    """Read installed Antigravity, Codex, and DSH versions."""
    import shutil

    versions: dict[str, str] = {}
    local_app = os.environ.get("LOCALAPPDATA", "")
    agy_exe = Path(local_app) / "Programs" / "antigravity" / "Antigravity.exe"

    ps = (
        f"$agy = '{str(agy_exe).replace(chr(39), chr(39)*2)}'; "
        "$res = @{}; "
        "if (Test-Path $agy) { $res['antigravity'] = (Get-Item $agy).VersionInfo.ProductVersion }; "
        "$pkg = Get-AppxPackage -Name 'OpenAI.Codex' -ErrorAction SilentlyContinue | Select-Object -First 1; "
        "if ($pkg) { $res['chatgpt-codex'] = [string]$pkg.Version }; "
        "$res | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=6,
        ).strip()
        if out:
            data = json.loads(out)
            if isinstance(data, dict):
                for k, v in data.items():
                    if v:
                        versions[str(k)] = str(v)
    except Exception:
        pass

    dsh_bin = shutil.which("dsh")
    if dsh_bin:
        try:
            dsh_ver = subprocess.check_output(
                [dsh_bin, "--version"],
                text=True,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                timeout=4,
            ).strip()
            if dsh_ver:
                versions["dsh"] = dsh_ver.splitlines()[0].strip()
        except Exception:
            pass
    return versions


def _is_antigravity_cdp_enabled() -> tuple[bool, bool]:
    """Return (antigravity_running, cdp_flag_present)."""
    ps = (
        "$p = Get-CimInstance Win32_Process -Filter \"Name='Antigravity.exe'\" "
        "| Where-Object { $_.CommandLine -notlike '*--type=*' } | Select-Object -First 1; "
        "if (-not $p) { 'NOT_RUNNING' } "
        "elseif ($p.CommandLine -like '*--remote-debugging-port*') { 'CDP_OK' } "
        "else { 'CDP_MISSING' }"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=5,
        ).strip()
        if out == "CDP_OK":
            return True, True
        if out == "CDP_MISSING":
            return True, False
        return False, False
    except Exception:
        return False, False


def check_skin_patch(patch: SkinPatchEntry) -> SkinPatchStatus:
    if patch.cwd and not Path(patch.cwd).exists():
        return SkinPatchStatus(patch.id, "missing", "未检测到本地补丁目录", patch.cwd)

    if not patch.check_cmd.strip():
        if patch.id == "obsidian-prism":
            running, cdp_ok = _is_antigravity_cdp_enabled()
            if running and not cdp_ok:
                return SkinPatchStatus(
                    patch.id,
                    "needs_repair",
                    "Antigravity 缺少 --remote-debugging-port 参数，壁纸与 TOKEN 胶囊未注入（点「重打」带参重启即可恢复）",
                    "Host running without --remote-debugging-port",
                )
            if running and cdp_ok:
                return SkinPatchStatus(patch.id, "ok", "CDP 调试桥接已开启（壁纸与 TOKEN 胶囊正常）", "CDP_OK")
            return SkinPatchStatus(patch.id, "ok", "就绪（下次通过 DevDock 启动将自动携带 CDP 参数）", "NOT_RUNNING")
        return SkinPatchStatus(patch.id, "manual", "未配置自动体检命令，可手动重打", patch.notes)

    try:
        proc = subprocess.run(
            patch.check_cmd,
            shell=True,
            cwd=patch.cwd if (patch.cwd and Path(patch.cwd).exists()) else None,
            capture_output=True,
            text=True,
            creationflags=CREATE_NO_WINDOW,
            timeout=15,
        )
        output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        output = output.strip()

        if proc.returncode != 0:
            return SkinPatchStatus(patch.id, "needs_repair", "体检异常，建议重打补丁", output)

        if "桌面补丁缺失" in output:
            return SkinPatchStatus(
                patch.id,
                "needs_repair",
                "检测到猫头底栏补丁缺失（客户端升级已覆写），点「重打」即可恢复",
                output,
            )

        if patch.healthy_markers:
            missing_markers = [m for m in patch.healthy_markers if m not in output]
            if missing_markers:
                return SkinPatchStatus(
                    patch.id,
                    "needs_repair",
                    "检测到补丁未生效（可能因客户端升级被覆写）",
                    output,
                )
        return SkinPatchStatus(patch.id, "ok", "补丁正常生效中", output)
    except Exception as exc:
        return SkinPatchStatus(patch.id, "error", f"体检执行失败：{exc}", str(exc))


def check_all_skin_patches(cfg: DevDockConfig) -> dict[str, SkinPatchStatus]:
    return {p.id: check_skin_patch(p) for p in cfg.skin_patches}


def run_skin_patch_action(
    patch: SkinPatchEntry,
    action: str,  # "repair" | "restore"
    orchestrator: SuiteOrchestrator,
    cfg: DevDockConfig,
    auto_restart_client: bool = True,
) -> tuple[bool, str]:
    cmd = patch.repair_cmd if action == "repair" else patch.restore_cmd
    action_label = "重打补丁" if action == "repair" else "恢复原版"
    is_cdp_relaunch_only = (action == "repair" and patch.id == "obsidian-prism" and not cmd.strip())
    if not cmd.strip() and not is_cdp_relaunch_only:
        return False, f"{patch.name} 未配置{action_label}命令"
    if patch.cwd and not Path(patch.cwd).exists():
        return False, f"找不到补丁目录：{patch.cwd}"

    client_app = cfg.get_app(patch.client_app_id)
    if client_app and client_app.id == "antigravity" and "--remote-debugging-port=0" not in client_app.args:
        client_app.args.append("--remote-debugging-port=0")
        save_config(cfg)

    was_running = False
    if patch.require_stop_client and client_app and client_app.is_configured:
        st = orchestrator.inspect_one(client_app)
        was_running = st.state in ("running", "background")
        if was_running:
            if not auto_restart_client:
                return False, f"请先关闭 {client_app.name} 再执行{action_label}（或勾选自动关停重启）"
            ok_stop, stop_msg = orchestrator.stop_app(client_app, sweep_all_matches=False)
            if not ok_stop:
                return False, f"关闭 {client_app.name} 失败，已中止：{stop_msg}"

    if is_cdp_relaunch_only:
        ok = True
        out = "已使用 --remote-debugging-port=0 重新拉起 Antigravity，壁纸与 TOKEN 胶囊将自动注入"
        if client_app:
            orchestrator.start_app(client_app)
    else:
        try:
            proc = subprocess.run(
                cmd,
                shell=True,
                cwd=patch.cwd if (patch.cwd and Path(patch.cwd).exists()) else None,
                capture_output=True,
                text=True,
                creationflags=CREATE_NO_WINDOW,
                timeout=60,
            )
            out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            ok = proc.returncode == 0
        except Exception as exc:
            ok = False
            out = str(exc)

        if was_running and auto_restart_client and client_app:
            orchestrator.start_app(client_app)

    if ok:
        vers = detect_client_versions()
        if vers:
            cfg.last_client_versions.update(vers)
            save_config(cfg)
        last_line = out.splitlines()[-1] if out else "执行成功"
        return True, f"{patch.name} {action_label}完成：{last_line[:90]}"
    last_err = out.splitlines()[-1] if out else f"退出码 {proc.returncode}"
    return False, f"{patch.name} {action_label}失败：{last_err[:120]}"


def _read_metadata_from_dir(folder: Path) -> tuple[str, str, str]:
    """Return (display_name, version, github_repo) from plugin.json / package.json / SKILL.md."""
    name = folder.name
    version = ""
    repo = ""

    for rel in (".claude-plugin/plugin.json", "plugin.json", "package.json"):
        f = folder / rel
        if not f.exists():
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(data, dict):
                if not version and data.get("version"):
                    version = str(data["version"]).strip()
                if not repo:
                    repo = (
                        extract_github_repo(data.get("repository"))
                        or extract_github_repo(data.get("homepage"))
                        or extract_github_repo(data.get("bugs"))
                    )
        except Exception:
            pass

    if not repo and (folder / ".git").exists():
        try:
            remote = subprocess.check_output(
                ["git", "-C", str(folder), "remote", "get-url", "origin"],
                text=True,
                stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW,
                timeout=3,
            ).strip()
            repo = extract_github_repo(remote)
        except Exception:
            pass

    if not repo:
        readme = folder / "README.md"
        if readme.exists():
            try:
                head = readme.read_text(encoding="utf-8", errors="ignore")[:4000]
                for m in re.finditer(r"https?://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", head):
                    cand = m.group(1).rstrip(".")
                    if cand.lower().endswith("/" + folder.name.lower()):
                        repo = cand
                        break
            except Exception:
                pass

    return name, version, repo


def scan_extensions(cfg: DevDockConfig) -> list[ExtensionItem]:
    home = Path.home()
    roots = [
        ("antigravity", "plugin", home / ".gemini" / "config" / "plugins", set()),
        ("antigravity", "skill", home / ".gemini" / "config" / "skills", set()),
        ("dsh", "plugin", home / ".dsh" / "plugins", set()),
        ("dsh", "skill", home / ".dsh" / "skills", set()),
        ("dsh", "plugin", home / ".deepseek-harness" / "plugins", set()),
        ("dsh", "skill", home / ".deepseek-harness" / "skills", set()),
        ("codex", "skill", home / ".codex" / "skills", {".system"}),
        (
            "codex",
            "plugin",
            home / ".codex" / "plugins",
            {".plugin-appserver", ".remote-plugin-install-staging", "cache"},
        ),
        ("claude", "plugin", home / ".claude" / "plugins", set()),
        ("claude", "skill", home / ".claude" / "skills", set()),
    ]

    items: list[ExtensionItem] = []
    for client, kind, root, skip_names in roots:
        if not root.exists():
            continue
        for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if not child.is_dir() or child.name in skip_names:
                continue
            name, version, repo = _read_metadata_from_dir(child)
            key = f"{client}:{kind}:{child.name}"
            override = cfg.extension_overrides.get(key)
            if override:
                if override.repo.strip():
                    repo = extract_github_repo(override.repo) or override.repo.strip()
                update_cmd = override.update_cmd.strip()
            else:
                update_cmd = ""

            is_git = (child / ".git").exists()
            items.append(
                ExtensionItem(
                    key=key,
                    client=client,
                    kind=kind,
                    name=name,
                    path=str(child),
                    version=version,
                    repo=repo,
                    is_git=is_git,
                    update_cmd=update_cmd,
                    update_state="unchecked" if repo else "no_source",
                    update_note="" if repo else "未识别 GitHub 源（点「配源」可添加）",
                )
            )
    return items


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _fetch_github_latest(repo: str) -> tuple[str, str, str]:
    """Return (latest_version, html_url, error_msg) without hitting GitHub API rate limits."""
    headers = {"User-Agent": "Mozilla/5.0 DevDock-UpdateChecker/0.1"}

    # Method 1: Follow-free HEAD/GET on github.com/<repo>/releases/latest -> 302 Location .../tag/<ver>
    latest_url = f"https://github.com/{repo}/releases/latest"
    opener = urllib.request.build_opener(_NoRedirect())
    req = urllib.request.Request(latest_url, headers=headers)
    try:
        with opener.open(req, timeout=8) as resp:
            final_url = resp.geturl()
            m = re.search(r"/releases/tag/([^/?#]+)", final_url)
            if m:
                tag = urllib.request.unquote(m.group(1)).strip()
                return tag.lstrip("vV"), final_url, ""
    except urllib.error.HTTPError as exc:
        if exc.code in (301, 302, 303, 307, 308):
            loc = exc.headers.get("Location", "")
            m = re.search(r"/releases/tag/([^/?#]+)", loc)
            if m:
                tag = urllib.request.unquote(m.group(1)).strip()
                full_url = loc if loc.startswith("http") else f"https://github.com{loc}"
                return tag.lstrip("vV"), full_url, ""
        elif exc.code == 404:
            return "", f"https://github.com/{repo}", "仓库不存在或私有"
    except Exception:
        pass

    # Method 2: Fallback to git ls-remote --tags --refs (also zero API rate limit)
    try:
        out = subprocess.check_output(
            ["git", "ls-remote", "--tags", "--refs", f"https://github.com/{repo}.git"],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=10,
        )
        tags: list[str] = []
        for line in out.splitlines():
            parts = line.strip().split()
            if len(parts) == 2 and parts[1].startswith("refs/tags/"):
                tag = parts[1].removeprefix("refs/tags/").strip()
                if re.search(r"\d+\.\d+", tag):
                    tags.append(tag)
        if tags:
            best = max(tags, key=_parse_version_tuple)
            return best.lstrip("vV"), f"https://github.com/{repo}/tags", ""
        return "", f"https://github.com/{repo}/releases", "未发布 Release/Tag"
    except Exception as exc:
        return "", f"https://github.com/{repo}/releases", f"检查失败：{exc}"


def check_extensions_updates(items: list[ExtensionItem]) -> list[ExtensionItem]:
    targets = [it for it in items if it.repo]
    if not targets:
        return items

    def _check_one(it: ExtensionItem) -> None:
        latest, url, err = _fetch_github_latest(it.repo)
        it.latest_url = url
        if err:
            it.update_state = "error"
            it.update_note = err
            return
        it.latest_version = latest
        if _is_newer_version(latest, it.version):
            it.update_state = "update_available"
            it.update_note = f"发现新版 {latest}"
        else:
            it.update_state = "up_to_date"
            it.update_note = "已是最新"

    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_check_one, it) for it in targets]
        for fut in as_completed(futs):
            fut.result()
    return items


PRESERVE_USER_FILES = {
    "config.json",
    "settings.json",
    "agents.local.md",
    ".env",
    ".patched-shortcuts.json",
    ".office-viewer-install.json",
    ".agy-meme-install",
}


def _resolve_release_zip_url(repo: str, tag: str) -> str:
    """Find best .zip asset from GitHub release page (no API rate limit), fallback to source archive."""
    headers = {"User-Agent": "Mozilla/5.0 DevDock-Updater/0.1"}
    repo_name = repo.split("/")[-1].lower()

    if tag:
        # Try both exact tag and v-prefixed tag for expanded_assets
        candidates_tags = [tag] if tag.lower().startswith("v") else [f"v{tag}", tag]
        for t in candidates_tags:
            url = f"https://github.com/{repo}/releases/expanded_assets/{urllib.request.quote(t)}"
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    html = resp.read().decode("utf-8", errors="ignore")
                zips = re.findall(r'href="(/' + re.escape(repo) + r'/releases/download/[^"]+\.zip)"', html)
                if zips:
                    # Prefer zip whose filename contains repo_name and is not macos/linux/dlc/pack only
                    def _score(href: str) -> tuple[int, int]:
                        fn = href.rsplit("/", 1)[-1].lower()
                        s = 0
                        if repo_name in fn:
                            s += 4
                        if "win" in fn or "windows" in fn:
                            s += 2
                        if any(bad in fn for bad in ("macos", "darwin", "linux", "pack", "dlc", "claude")):
                            s -= 5
                        return (s, -len(fn))

                    best = max(zips, key=_score)
                    if _score(best)[0] >= 0:
                        return f"https://github.com{best}"
            except Exception:
                continue

        # Fallback to GitHub source archive for that tag
        for t in candidates_tags:
            arch = f"https://github.com/{repo}/archive/refs/tags/{urllib.request.quote(t)}.zip"
            req = urllib.request.Request(arch, method="HEAD", headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=8):
                    return arch
            except Exception:
                continue

    return f"https://github.com/{repo}/archive/HEAD.zip"


def _locate_extracted_source(extract_root: Path, item: ExtensionItem) -> Path:
    entries = [p for p in extract_root.iterdir() if p.name != "__MACOSX"]
    root = entries[0] if (len(entries) == 1 and entries[0].is_dir()) else extract_root

    # For single Skill repos containing multiple skills, find matching subfolder
    if item.kind == "skill" and not (root / "SKILL.md").exists():
        for cand in (
            root / item.name,
            root / "skills" / item.name,
            root / ".claude" / "skills" / item.name,
        ):
            if cand.is_dir() and (cand / "SKILL.md").exists():
                return cand
        for sk in root.rglob("SKILL.md"):
            if sk.parent.name.lower() == item.name.lower():
                return sk.parent
    return root


def _sync_directory_preserving_user_files(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for child in src.iterdir():
        if child.name == ".git":
            continue
        target = dst / child.name
        if child.is_file():
            if target.exists() and child.name.lower() in PRESERVE_USER_FILES:
                continue
            shutil.copy2(child, target)
        elif child.is_dir():
            _sync_directory_preserving_user_files(child, target)


def _run_installer_script_if_present(src_dir: Path) -> tuple[bool, bool, str]:
    """Run bundled Windows update/install script if present. Returns (ran, ok, msg)."""
    # Prefer non-interactive PowerShell scripts over .bat (which may call pause)
    for ps_name in ("update.ps1", "install.ps1"):
        script = src_dir / ps_name
        if script.exists():
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                cwd=str(src_dir),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                encoding="utf-8",
                errors="ignore",
                creationflags=CREATE_NO_WINDOW,
                timeout=120,
            )
            out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            last = out.splitlines()[-1] if out else f"{ps_name} 退出码 {proc.returncode}"
            return True, proc.returncode == 0, last

    for bat_name in ("update.bat", "install.bat"):
        script = src_dir / bat_name
        if script.exists():
            # Strip trailing pause if any by piping echo.|cmd
            proc = subprocess.run(
                f'echo.| cmd /c "{script}"',
                shell=True,
                cwd=str(src_dir),
                capture_output=True,
                encoding="utf-8",
                errors="ignore",
                creationflags=CREATE_NO_WINDOW,
                timeout=120,
            )
            out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            last = out.splitlines()[-1] if out else f"{bat_name} 退出码 {proc.returncode}"
            return True, proc.returncode == 0, last

    return False, False, ""


def run_extension_update(item: ExtensionItem) -> tuple[bool, str]:
    # 1. Explicit custom update command
    cmd = item.update_cmd.strip()
    if not cmd and item.is_git:
        cmd = "git pull --ff-only"

    if cmd:
        try:
            proc = subprocess.run(
                cmd,
                shell=True,
                cwd=item.path,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                encoding="utf-8",
                errors="ignore",
                creationflags=CREATE_NO_WINDOW,
                timeout=90,
            )
            out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            last = out.splitlines()[-1] if out else "完成"
            if proc.returncode == 0:
                return True, f"{item.name} 更新完成：{last[:90]}"
            return False, f"{item.name} 更新失败：{last[:120]}"
        except Exception as exc:
            return False, f"{item.name} 更新异常：{exc}"

    # 2. Automatic GitHub Release / archive download & safe update
    if not item.repo:
        return False, f"{item.name} 尚未配置 GitHub 仓库或更新命令，请先点「配源」"

    backup_root = Path(tempfile.gettempdir()) / "devdock-ext-backup"
    backup_root.mkdir(parents=True, exist_ok=True)
    backup_dir = backup_root / f"{item.name}-{int(time.time())}"

    try:
        zip_url = _resolve_release_zip_url(item.repo, item.latest_version)
        with tempfile.TemporaryDirectory(prefix="devdock-upd-") as tmp:
            tmp_path = Path(tmp)
            zip_file = tmp_path / "pkg.zip"
            req = urllib.request.Request(zip_url, headers={"User-Agent": "Mozilla/5.0 DevDock-Updater/0.1"})
            with urllib.request.urlopen(req, timeout=45) as resp, open(zip_file, "wb") as fh:
                shutil.copyfileobj(resp, fh)

            extract_dir = tmp_path / "extracted"
            with zipfile.ZipFile(zip_file, "r") as zf:
                zf.extractall(extract_dir)

            src_dir = _locate_extracted_source(extract_dir, item)
            dst_dir = Path(item.path)

            # Backup existing directory before mutating
            if dst_dir.exists():
                shutil.copytree(dst_dir, backup_dir, dirs_exist_ok=True)

            # Prefer bundled installer if this is a full plugin package
            if item.kind == "plugin":
                ran, ok, msg = _run_installer_script_if_present(src_dir)
                if ran:
                    if ok:
                        return True, f"{item.name} 已自动拉取并运行安装脚本完成（备份：{backup_dir.name}）"
                    return False, f"{item.name} 安装脚本执行失败（旧版已备份至 {backup_dir}）：{msg[:100]}"

            # Otherwise sync files safely while preserving local user configs
            _sync_directory_preserving_user_files(src_dir, dst_dir)
            ver_tag = item.latest_version or "最新源码"
            return True, f"{item.name} 已更新至 {ver_tag}（旧版备份：{backup_dir.name}）"
    except Exception as exc:
        return False, f"{item.name} 自动更新失败：{exc}"
