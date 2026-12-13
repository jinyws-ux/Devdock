param(
    [switch]$AutoLaunch
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonW = (Get-Command pythonw.exe -ErrorAction Stop).Source
$LaunchScript = Join-Path $ProjectRoot "launch.pyw"
$IconPath = Join-Path $ProjectRoot "assets\devdock.ico"

# Ensure icon exists
& (Get-Command python.exe -ErrorAction Stop).Source -c "import sys; sys.path.insert(0, r'$ProjectRoot'); from devdock.icons import ensure_icon; ensure_icon()"

$Desktop = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $Desktop "DevDock.lnk"

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $PythonW
$Shortcut.Arguments = if ($AutoLaunch) { "`"$LaunchScript`" --launch" } else { "`"$LaunchScript`"" }
$Shortcut.WorkingDirectory = $ProjectRoot
$Shortcut.IconLocation = "$IconPath,0"
$Shortcut.Description = "DevDock Suite Launcher"
$Shortcut.Save()

Write-Host "Created shortcut: $ShortcutPath"
