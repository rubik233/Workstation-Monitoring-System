# ============================================================
#  Workstation Monitor Agent - Background Installer (helper)
#  Generates a hidden VBS launcher (pythonw.exe, no window) and
#  a Startup-folder shortcut so the agent auto-starts at logon
#  and survives closing any terminal window.
#  No admin rights required.
# ============================================================
param(
    [Parameter(Mandatory=$true)][string]$AgentDir,
    [Parameter(Mandatory=$true)][string]$Pythonw,
    [Parameter(Mandatory=$true)][string]$Server,
    [Parameter(Mandatory=$true)][string]$Wsid
)

$ErrorActionPreference = "Stop"

Write-Host "AgentDir : $AgentDir"
Write-Host "Pythonw  : $Pythonw"
Write-Host "Server   : $Server"
Write-Host "Wsid     : $Wsid"

$agentPy = Join-Path $AgentDir "agent.py"
if (-not (Test-Path $agentPy)) {
    Write-Host "[ERROR] agent.py not found at: $agentPy"
    exit 1
}

# ---- 1) Build the hidden-launcher VBS ----
$vbsPath = Join-Path $AgentDir ("run_agent_{0}.vbs" -f $Wsid)
$vbsLines = @(
    'Set s = CreateObject("WScript.Shell")',
    ('s.CurrentDirectory = "{0}"' -f $AgentDir),
    ('cmd = """{0}"" ""{1}"" --server {2} --id {3}"' -f $Pythonw, $agentPy, $Server, $Wsid),
    's.Run cmd, 0, False'
)
$vbsContent = ($vbsLines -join "`r`n")
# VBS must be ANSI/ASCII (no BOM). Paths here are ASCII-safe except AgentDir
# which may contain Chinese chars -> use Default (system ANSI) encoding.
[System.IO.File]::WriteAllText($vbsPath, $vbsContent, [System.Text.Encoding]::Default)
Write-Host "Created launcher: $vbsPath"

# ---- 2) Create Startup-folder shortcut -> the VBS ----
$startup = [System.Environment]::GetFolderPath("Startup")
$lnkPath = Join-Path $startup ("WSAgent_{0}.lnk" -f $Wsid)
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnkPath)
$sc.TargetPath = "wscript.exe"
$sc.Arguments = ('"{0}"' -f $vbsPath)
$sc.WorkingDirectory = $AgentDir
$sc.WindowStyle = 7
$sc.Description = ("Workstation Monitor Agent {0}" -f $Wsid)
$sc.Save()
Write-Host "Created startup shortcut: $lnkPath"

# ---- 3) Launch immediately (hidden) ----
# Stop any existing instance for this wsid is hard to target precisely;
# rely on user running uninstall first if reinstalling. Just start now.
Start-Process -FilePath "wscript.exe" -ArgumentList ('"{0}"' -f $vbsPath) -WindowStyle Hidden
Write-Host "Agent launched in background."
