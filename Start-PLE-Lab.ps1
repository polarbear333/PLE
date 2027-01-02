# Prepare a private worker from this checkout. No inference on startup.
[CmdletBinding()]
param(
    [switch]$ContextStudy,
    [switch]$PrepareOnly,
    [switch]$Connect,
    [ValidateRange(1024,65535)][int]$Port = 8770,
    [string]$LinuxLab
)
$ErrorActionPreference = 'Stop'
if ($PrepareOnly -and $Connect) { throw 'Use either -PrepareOnly or -Connect.' }
$Lab = Join-Path $env:LOCALAPPDATA 'PLE-I7'
$Url = "http://127.0.0.1:$Port"
if (-not $PrepareOnly -and (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)) {
    $Status = Invoke-RestMethod -Uri "$Url/status.json" -TimeoutSec 4
    $Expected = if ($ContextStudy) { 4 } else { 10 }
    if ($Status.runs.Count -ne $Expected -or $Status.runs[0].arm -ne 'Basic') {
        throw 'This port is in use by a different service or study. Choose another -Port.'
    }
    Write-Output "Reusing the existing lab at $Url/ ($($Status.phase)). Use a new port to load changed code."
    if ($Connect) { Start-Process -FilePath "$Url/access" }
    return
}
$PreviousPath = $env:PYTHONPATH
Push-Location -LiteralPath $PSScriptRoot
try {
    $Revision = git rev-parse HEAD
    if ($LASTEXITCODE -ne 0) { throw 'Run this from a Git checkout.' }
    $PythonVersion = python -B -c "import sys; assert sys.version_info >= (3,11); print('%d%d' % sys.version_info[:2])"
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.11 or newer on Windows.' }
    $Deps = Join-Path $Lab "host-py$PythonVersion-v1"
    if (-not (Test-Path -LiteralPath (Join-Path $Deps 'jwt\__init__.py'))) {
        python -B -m pip install --disable-pip-version-check --target "$Deps" -r host-requirements.txt
        if ($LASTEXITCODE -ne 0) { throw 'Could not install the pinned Windows dependencies.' }
    }
    $env:PYTHONPATH = "$Deps;$PSScriptRoot\entry;$PSScriptRoot\tests"
    python -B -c "import jwt, cryptography; assert jwt.__version__ == '2.15.1' and cryptography.__version__ == '51.0.1'"
    if ($LASTEXITCODE -ne 0) { throw "Review pinned dependencies in $Deps." }
    python -B -X utf8 -m unittest discover -s tests -p 'test_plan*.py' -q
    if ($LASTEXITCODE -ne 0) { throw 'Windows transport or login tests failed.' }
    python -B -X utf8 -m tools.rehearsals.queue_rehearsal
    if ($LASTEXITCODE -ne 0) { throw 'Offline queue rehearsal failed.' }
    $ArgsWSL = @('--cd',$PSScriptRoot,'--exec','python3','-B','tools/stage_lab.py','--revision',$Revision)
    if ($LinuxLab) { $ArgsWSL += @('--lab',$LinuxLab) }
    if ($ContextStudy) { $ArgsWSL += '--context-study' }
    $Result = & wsl.exe @ArgsWSL
    if ($LASTEXITCODE -ne 0) { throw 'WSL preparation failed. Check the private worker log above.' }
    $Ready = $Result | ConvertFrom-Json
    if ($Ready.stage -notmatch '^/var/tmp/ple-plan-lab-[A-Za-z0-9_-]+$') { throw 'Unexpected stage path.' }
    $Local = Join-Path $Lab (Split-Path -Leaf $Ready.stage)
    [void][IO.Directory]::CreateDirectory($Local)
    $Report = Join-Path $Local 'checks.json'
    $Checks = @($Ready.tests) + @(@{name='Windows host';status='passed';detail='Sign-in, wire protocol, monitor and synthetic queue'})
    [IO.File]::WriteAllText($Report,(ConvertTo-Json -InputObject $Checks),[Text.UTF8Encoding]::new($false))
    Write-Output "Prepared $($Ready.stage) from working tree based on $Revision"
    if ($PrepareOnly) { return }
    # Reuse a single previous registration in place. No credentials enter the checkout.
    $Identity = Join-Path $Lab 'identity'
    if (-not (Test-Path -LiteralPath $Identity)) {
        $Prior = @(Get-ChildItem -Path "$Lab\ple-plan-lab-*\identity\ple-registrations.json" -File)
        if ($Prior.Count -eq 1) { $Identity = $Prior[0].DirectoryName }
    }
    $Params = @{ Stage=$Ready.stage; Report=$Report; DependencyPath=$Deps; Port=$Port;
                 ContextStudy=$ContextStudy; Identity=$Identity; Connect=$Connect }
    & "$PSScriptRoot\tools\start_ple_plan.ps1" @Params
    Write-Output "Monitor $Url/   Access $Url/access"
} finally {
    $env:PYTHONPATH = $PreviousPath
    Pop-Location
}
