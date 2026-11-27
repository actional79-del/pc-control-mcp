"""Windows UI Automation: read and operate the controls of ANY program (buttons, fields, menus, lists, tabs).

Uses .NET's UIAutomationClient that ships with Windows PowerShell 5.1 — nothing to install. Values are passed
through environment variables, never pasted into script text, so a control name cannot inject code.
"""

import base64
import json
import os
import re
import subprocess
import time

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_COMMON = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$A = [System.Windows.Automation.AutomationElement]
function Rect($el) {
  $r = $el.Current.BoundingRectangle
  if ([double]::IsInfinity($r.X) -or [double]::IsNaN($r.X) -or $r.Width -le 0) { return $null }
  return @{ x = [int]$r.X; y = [int]$r.Y; w = [int]$r.Width; h = [int]$r.Height }
}
function Info($el, $d) {
  $c = $el.Current
  $o = [ordered]@{ depth = $d; name = $c.Name; type = $c.ControlType.ProgrammaticName -replace '^ControlType\.', '';
                   id = $c.AutomationId; enabled = $c.IsEnabled }
  $r = Rect $el; if ($r) { $o.rect = $r }
  try { $v = $el.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
        if ($v -and $v.Length -le 200) { $o.value = $v } } catch {}
  return $o
}
$root = $A::FromHandle([IntPtr][int64]$env:PCC_HWND)
"""

_INSPECT = _COMMON + r"""
$max = [int]$env:PCC_MAX; $depth = [int]$env:PCC_DEPTH; $filter = $env:PCC_FILTER
$walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker
$out = New-Object System.Collections.Generic.List[object]
function Walk($el, $d) {
  if ($out.Count -ge $max) { return }
  $i = Info $el $d
  if (-not $filter -or ($i.name -like "*$filter*") -or ($i.id -like "*$filter*")) { $out.Add($i) }
  if ($d -ge $depth) { return }
  $ch = $walker.GetFirstChild($el)
  while ($ch -ne $null -and $out.Count -lt $max) { Walk $ch ($d + 1); $ch = $walker.GetNextSibling($ch) }
}
Walk $root 0
ConvertTo-Json -InputObject ([object[]]$out.ToArray()) -Depth 4 -Compress
"""

_ACT = _COMMON + r"""
$name = $env:PCC_NAME; $aid = $env:PCC_AID; $ctype = $env:PCC_TYPE; $action = $env:PCC_ACTION
$index = [int]$env:PCC_INDEX
$scope = [System.Windows.Automation.TreeScope]::Descendants
$all = $root.FindAll($scope, [System.Windows.Automation.Condition]::TrueCondition)
function Usable($e) {   # prefer controls that can do the requested action (a label and its field often share a name)
  try {
    switch ($action) {
      'set_value' { return [bool]$e.GetCurrentPropertyValue($A::IsValuePatternAvailableProperty) }
      'toggle'    { return [bool]$e.GetCurrentPropertyValue($A::IsTogglePatternAvailableProperty) }
      'select'    { return [bool]$e.GetCurrentPropertyValue($A::IsSelectionItemPatternAvailableProperty) }
      'click'     { return ([bool]$e.GetCurrentPropertyValue($A::IsInvokePatternAvailableProperty) -or
                            [bool]$e.GetCurrentPropertyValue($A::IsTogglePatternAvailableProperty) -or
                            [bool]$e.GetCurrentPropertyValue($A::IsSelectionItemPatternAvailableProperty)) }
      default     { return $true }
    }
  } catch { return $false }
}
function TypeOk($e) { return (-not $ctype) -or ($e.Current.ControlType.ProgrammaticName -like "*$ctype") }
$cands = @()
foreach ($e in $all) {
  $c = $e.Current
  if ($aid -and $c.AutomationId -ne $aid) { continue }
  if ($name -and $c.Name -ne $name) { continue }
  if (-not (TypeOk $e)) { continue }
  if (-not $name -and -not $aid -and -not $ctype) { continue }
  $cands += $e
}
if ($cands.Count -eq 0 -and $name) {   # partial, case-insensitive name
  foreach ($e in $all) { if ($e.Current.Name -like "*$name*" -and (TypeOk $e)) { $cands += $e } }
}
$usable = @($cands | Where-Object { Usable $_ })
$pick = if ($usable.Count -gt 0) { $usable } else { $cands }
$el = $null
if ($pick.Count -gt $index) { $el = $pick[$index] }
if ($el -eq $null) { ConvertTo-Json -Compress @{ found = $false; candidates = $cands.Count }; exit }
$method = ''
function TryP($pat) { try { return $el.GetCurrentPattern($pat) } catch { return $null } }
switch ($action) {
  'set_value' { $p = TryP ([System.Windows.Automation.ValuePattern]::Pattern)
                if ($p) { try { $p.SetValue($env:PCC_TEXT); $method = 'value' } catch { $method = '' } } }
  'focus'     { try { $el.SetFocus(); $method = 'focus' } catch { $method = '' } }
  'expand'    { $p = TryP ([System.Windows.Automation.ExpandCollapsePattern]::Pattern); if ($p) { $p.Expand(); $method = 'expand' } }
  'collapse'  { $p = TryP ([System.Windows.Automation.ExpandCollapsePattern]::Pattern); if ($p) { $p.Collapse(); $method = 'collapse' } }
  'toggle'    { $p = TryP ([System.Windows.Automation.TogglePattern]::Pattern); if ($p) { $p.Toggle(); $method = 'toggle' } }
  'select'    { $p = TryP ([System.Windows.Automation.SelectionItemPattern]::Pattern); if ($p) { $p.Select(); $method = 'select' } }
  default {
    $p = TryP ([System.Windows.Automation.InvokePattern]::Pattern)
    if ($p) { $p.Invoke(); $method = 'invoke' }
    else { $p = TryP ([System.Windows.Automation.TogglePattern]::Pattern)
      if ($p) { $p.Toggle(); $method = 'toggle' }
      else { $p = TryP ([System.Windows.Automation.SelectionItemPattern]::Pattern)
        if ($p) { $p.Select(); $method = 'select' }
        else { $p = TryP ([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
          if ($p) { $p.Expand(); $method = 'expand' } } } }
  }
}
$res = Info $el 0
$res.found = $true; $res.method = $method
ConvertTo-Json -InputObject $res -Compress -Depth 3
"""


_AT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, WindowsBase
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$pt = New-Object System.Windows.Point([double]$env:PCC_X, [double]$env:PCC_Y)
$el = [System.Windows.Automation.AutomationElement]::FromPoint($pt)
$c = $el.Current
$p = ''
try { $p = (Get-Process -Id $c.ProcessId -ErrorAction Stop).ProcessName + '.exe' } catch {}
$inv = $false; try { $inv = [bool]$el.GetCurrentPropertyValue([System.Windows.Automation.AutomationElement]::IsInvokePatternAvailableProperty) } catch {}
$done = $false
if ($env:PCC_INVOKE -eq '1' -and $inv) {
  try { $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); $done = $true } catch {}
}
ConvertTo-Json -Compress -InputObject ([ordered]@{ name = $c.Name; type = ($c.ControlType.ProgrammaticName -replace '^ControlType\.', '');
  id = $c.AutomationId; pid = $c.ProcessId; process = $p; enabled = $c.IsEnabled; invokable = $inv; invoked = $done })
"""


class UiaError(Exception):
    pass


def _run(script, env_extra, timeout=30):
    env = dict(os.environ)
    env.update({k: str(v) for k, v in env_extra.items() if v is not None})
    env["__COMPAT_LAYER"] = "HighDpiAware"   # real screen pixels, the same space our clicks use
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    r = subprocess.run(["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-EncodedCommand", enc], capture_output=True, timeout=timeout, env=env, creationflags=NOWIN)
    out = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode != 0 or not out:
        err = r.stderr.decode("utf-8", "replace")
        msgs = re.findall(r'<S S="Error">(.*?)</S>', err) or err.strip().splitlines()
        msg = (msgs[0] if msgs else "UI Automation failed").replace("_x000D__x000A_", " ").strip()
        raise UiaError(msg[:300])
    try:
        return json.loads(out.splitlines()[-1])
    except ValueError:
        raise UiaError("unexpected UI Automation output")


def inspect(hwnd, max_depth=4, max_elements=150, name_filter=""):
    items = _run(_INSPECT, {"PCC_HWND": int(hwnd), "PCC_DEPTH": max(0, min(int(max_depth), 12)),
                            "PCC_MAX": max(1, min(int(max_elements), 600)), "PCC_FILTER": name_filter or ""})
    if isinstance(items, dict):
        items = [items]
    return {"hwnd": int(hwnd), "count": len(items), "elements": items,
            "hint": "Use ui_action with name or automation id; rect is in real screen pixels (coordinate_space=screen)."}


def act(hwnd, action="click", name="", automation_id="", control_type="", text="", index=0):
    if not name and not automation_id and not control_type:
        raise UiaError("give name, automation_id, or control_type (+ index) of the control")
    env = {"PCC_HWND": int(hwnd), "PCC_NAME": name or "", "PCC_AID": automation_id or "",
           "PCC_TYPE": control_type or "", "PCC_ACTION": action, "PCC_TEXT": text or "",
           "PCC_INDEX": max(0, int(index or 0))}
    res = _run(_ACT, env)
    if not res.get("found"):
        # Chromium/Electron apps build their accessibility tree on the first request: ask once more.
        time.sleep(1.0)
        res = _run(_ACT, env)
    if not res.get("found"):
        what = name or automation_id or f"{control_type} #{index}"
        raise UiaError(f"no control '{what}' in that window (use ui_inspect)")
    return res


def element_at(x, y, invoke=False):
    """The control under a screen point: name, type, process (used to classify clicks before they happen).
    invoke=True also activates it through UI Automation when it supports that (used for Chromium pages)."""
    try:
        return _run(_AT, {"PCC_X": int(x), "PCC_Y": int(y), "PCC_INVOKE": "1" if invoke else "0"}, timeout=15)
    except (UiaError, subprocess.TimeoutExpired):
        return {"name": "", "type": "", "process": "", "unknown": True}
