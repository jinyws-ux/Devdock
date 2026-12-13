# DevDock

轻量级 Windows AI 开发套件、插件/Skill 与项目雷达管家（系统托盘 + 暗色迷你控制中心）。

专为同时使用 **Antigravity**、**DeepSeek Harness (DSH)**、**ChatGPT / Codex**、**Claude Code**、**Agent HUD** 等 AI 开发工具的开发者设计：开机一键拉起、收工逆序清干净进程树、客户端升级后一键打回皮肤与 CDP 补丁，并统一追踪多端插件与 Skill 的 GitHub 更新。

## 核心特性

- **首次启动零配置自动探测**：自动扫描本机已安装的 Antigravity、DeepSeek Harness（桌面端或 `dsh` CLI）、ChatGPT/Codex（MSIX AUMID 免疫商店升级）、Agent HUD 等工具，并生成本地私有 `suites.json`（不污染 Git 仓库）。
- **有序启停 & 三段式进程树清理**：
  - 按优先级正序启动（如基础设施先启，客户端后启），已运行时自动唤起置顶不双开；
  - 收工时按严格逆序先发 `WM_CLOSE` 优雅退出，超时再按「进程树 + 路径白名单」精准清理残留子进程，不误杀系统服务与无关进程。
- **插件 & Skill 更新雷达（免 GitHub API 限流）**：
  - 统一扫描 Antigravity（`~/.gemini/config/{plugins,skills}`）、DeepSeek Harness（`~/.dsh` / `~/.deepseek-harness`）、Codex（`~/.codex/{plugins,skills}`）与 Claude Code（`~/.claude/{plugins,skills}`）；
  - 采用 GitHub Release 302 重定向 + `git ls-remote --tags` 并发检测最新版本，避免代理出口触发 `api.github.com` 403 限流；
  - 支持 Git 仓库插件一键 `git pull`，也支持点击「配源」为任意 Skill 绑定 GitHub 仓库与自定义更新命令。
- **皮肤与 CDP 补丁守卫（专治客户端升级掉皮）**：
  - 自动监控 Antigravity / Codex / DSH 版本号变化；
  - 自动识别本机已安装的 `Theme Canvas`、`Obsidian Prism`、`agy-capsule` 等补丁/CDP 插件；
  - 检测 Antigravity 是否携带 `--remote-debugging-port=0` 启动，客户端升级裸重启导致壁纸/胶囊消失时，一键自动「关停 → 重打补丁 → 带参重启」。
- **项目雷达**：界面内点「选目录」绑定你的项目根目录，自动展示子目录的 Git 分支与改动状态，一键开终端（优先 Windows Terminal）、开目录或联动开工。

## 快速上手（Windows 10 / 11）

> 环境要求：Python 3.10+（推荐 3.12+）

```powershell
# 1. 克隆仓库（或先 Fork 后克隆你自己的仓库）
git clone https://github.com/jinyws-ux/Devdock.git
cd Devdock

# 2. 一键安装依赖（PyQt6 + Pillow）并创建桌面快捷方式
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

双击桌面生成的 **`DevDock`** 快捷方式即可无黑框启动（点关闭 `×` 自动缩回系统托盘，右键托盘可彻底退出）。

### 命令行参数

- `pythonw launch.pyw`：打开托盘与控制面板
- `pythonw launch.pyw --launch`：启动并自动执行当前套件「一键开工」
- `pythonw launch.pyw --stop`：执行当前套件「一键收工」
- `pythonw launch.pyw --minimized`：仅静默驻留托盘

*(如需双击桌面图标即自动开工，可运行 `.\scripts\create_shortcut.ps1 -AutoLaunch`)*

## 二次开发目录说明

```text
DevDock/
├── launch.pyw               # 无黑框启动入口
├── suites.example.json      # 配置示例（运行时自动生成本地 suites.json，已 gitignore）
├── devdock/
│   ├── config.py            # 配置数据模型与读写
│   ├── discovery.py         # 本机 AI 客户端与皮肤补丁自动探测
│   ├── win32_proc.py        # 纯 ctypes Win32 进程树、窗口控制与 MSIX 枚举
│   ├── orchestrator.py      # 有序启停与三段式逆序进程树清理
│   ├── extensions.py        # 多端插件/Skill 扫描、免限流更新检测与补丁守卫
│   ├── projects.py          # 项目雷达（Git 状态与终端快捷启动）
│   ├── icons.py             # Pillow 程序化生成托盘与快捷方式图标
│   └── ui.py                # PyQt6 系统托盘与双标签页暗色控制中心
└── scripts/
    ├── setup.ps1            # 一键安装依赖与创建桌面快捷方式
    └── create_shortcut.ps1  # 创建/更新桌面快捷方式
```

## License

[MIT](LICENSE)
