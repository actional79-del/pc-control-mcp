# Creates the desktop shortcuts for PC Control MCP (current user only, no admin).
#   "PC Control MCP"              -> status window: link, approval code, live activity, Connect an app, STOP
#   "PC Control MCP (read-only)"  -> same window, read-only mode for every client
#   "PC Control MCP - STOP"       -> stops the server, the tunnel and every local (stdio) session immediately
#   -Desktop <folder>  puts the shortcuts in another folder (for a test), instead of your desktop
param([string]$Desktop = '')
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$desktop = if ($Desktop) { $Desktop } else { [Environment]::GetFolderPath('DesktopDirectory') }
$shell = New-Object -ComObject WScript.Shell

$python = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
if (-not $python -or $python -like '*WindowsApps*') {
    $python = (& py -3 -c "import sys; print(sys.executable)").Trim()
}
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
if (-not (Test-Path $pythonw)) { throw "pythonw.exe not found next to $python" }

function New-Link($name, $target, $arguments, $desc, $icon) {
    $lnk = $shell.CreateShortcut((Join-Path $desktop "$name.lnk"))
    $lnk.TargetPath = $target
    $lnk.Arguments = $arguments
    $lnk.WorkingDirectory = $here
    $lnk.Description = $desc
    $lnk.IconLocation = $icon
    $lnk.Save()
    Write-Host "Created: $name"
}

# Remove shortcuts of earlier versions (old product name).
foreach ($old in 'ChatGPT PC Control', 'ChatGPT PC Control (read-only)', 'ChatGPT PC Control - STOP',
                 'ChatGPT PC Control - Start', 'ChatGPT PC Control - Start (read-only)') {
    $p = Join-Path $desktop "$old.lnk"
    if (Test-Path $p) { Remove-Item $p; Write-Host "Removed old: $old" }
}

$script = '"' + (Join-Path $here 'pcctl.py') + '"'
$icon = Join-Path $here 'assets\icon.ico'
New-Link 'PC Control MCP' $pythonw "$script gui" `
    'Start PC Control MCP: status window, approval code, live activity and STOP' $icon
New-Link 'PC Control MCP (read-only)' $pythonw "$script gui --read-only" `
    'Start PC Control MCP in read-only mode' $icon
New-Link 'PC Control MCP - STOP' (Join-Path $here 'Stop-PCControl.cmd') '' `
    'Stop PC Control MCP, its tunnel and every local session immediately' "$env:SystemRoot\System32\shell32.dll,27"
