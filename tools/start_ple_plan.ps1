[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Stage,
    [Parameter(Mandatory=$true)][string]$Report,
    [Parameter(Mandatory=$true)][string]$DependencyPath,
    [ValidateRange(1024,65535)][int]$Port = 8769,
    [switch]$Connect,
    [switch]$ContextStudy,
    [string]$Identity
)
$ErrorActionPreference = 'Stop'
if ($Stage -notmatch '^/var/tmp/ple-plan-lab-[A-Za-z0-9_-]+$') {throw 'Expected the private PLE lab path in WSL.'}
$Repo = Split-Path -Parent $PSScriptRoot
$Report = (Resolve-Path -LiteralPath $Report).Path
$DependencyPath = (Resolve-Path -LiteralPath $DependencyPath).Path
$Address = "http://127.0.0.1:$Port"
$Expected = if ($ContextStudy) { 4 } else { 10 }
$PrivateRoot = Join-Path (Join-Path $env:LOCALAPPDATA 'PLE-I7') (Split-Path -Leaf $Stage)
$OutputDir = Join-Path $PrivateRoot 'public'
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    $Page = Invoke-WebRequest -UseBasicParsing -Uri "$Address/access" -TimeoutSec 4
    if ($Page.Content -notmatch 'PLE Lab') {throw 'The monitor port is already in use.'}
    Write-Output "PLE Lab is already listening at $Address/"
    $Status = Invoke-RestMethod -Uri "$Address/status.json" -TimeoutSec 4
    if ($Status.runs.Count -ne $Expected) {throw 'A different study is open. Use a different -Port.'}
    Write-Output ("{0} | {1} | {2}" -f $Status.phase,$Status.access,$Status.message)
    if ($Connect -and $Status.phase -in 'Paused','Awaiting sign-in','Check usage settings','Stopping') {
        Start-Process -FilePath "$Address/access"
    }
    return
}
[void][System.IO.Directory]::CreateDirectory($PrivateRoot)
if (Test-Path -LiteralPath (Join-Path $OutputDir 'status.json')) {
    Copy-Item -LiteralPath $OutputDir -Destination (Join-Path $PrivateRoot "previous-$Stamp") -Recurse
}
$PreviousPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = $DependencyPath
    $Python = (Get-Command python -CommandType Application | Select-Object -First 1).Source
    & $Python -B -c "import jwt,cryptography; assert jwt.__version__.startswith('2.')"
    if ($LASTEXITCODE -ne 0) {throw 'The host needs PyJWT with cryptography.'}
    & wsl.exe --cd $Stage --exec ./.venv/bin/python -B -c 'from tools.plan_lab import require_lab; require_lab()'
    if ($LASTEXITCODE -ne 0) {throw 'The staged PLE worker or one of its dependencies is unavailable.'}
    $Arguments = @('-B','-X','utf8','-m','tools.plan_host','--staged',$Stage,'--report',('"' + $Report + '"'),'--port',$Port)
    if ($ContextStudy) { $Arguments += '--context-study' }
    if ($Identity) { $Arguments += @('--identity',('"' + $Identity + '"')) }
    if ($Connect) { $Arguments += '--connect' }
    $Process = Start-Process -FilePath $Python -WorkingDirectory $Repo -ArgumentList $Arguments -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $PrivateRoot "$Stamp.out") -RedirectStandardError (Join-Path $PrivateRoot "$Stamp.err")
    for ($Index=0; $Index -lt 24; $Index++) {
        if ($Process.HasExited) {throw 'The local PLE host stopped. Check its private error log.'}
        try {
            $Status = Invoke-RestMethod -Uri "$Address/status.json" -TimeoutSec 2
            if ($Status.runs.Count -eq $Expected) {
                Write-Output ("PLE Lab {0} at {1}/ (pid {2})" -f $Status.phase,$Address,$Process.Id)
                return
            }
        } catch { Start-Sleep -Milliseconds 300 }
    }
    throw 'The PLE dashboard did not respond within the startup window.'
} finally {
    $env:PYTHONPATH = $PreviousPath
}
