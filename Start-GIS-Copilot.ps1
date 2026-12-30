[CmdletBinding()]
param(
    [ValidateSet('Inspector','Release')]
    [string]$Mode = 'Inspector',
    [ValidateRange(1, 65535)]
    [int]$Port = 8783,
    [string]$PythonPath = (Join-Path $PSScriptRoot '.venv/Scripts/python.exe'),
    [ValidateRange(0, 6)]
    [int]$Budget = 0,
    [switch]$Mock,
    [switch]$LiveAI
)

$ErrorActionPreference = 'Stop'
if ($Mode -eq 'Release' -and ($Budget -or $Mock)) {
    throw 'Budget and Mock apply to Inspector mode. Use -Mode Release -LiveAI for the release planner.'
}
if ($Mode -eq 'Inspector' -and $LiveAI) {
    throw 'LiveAI applies to Release mode. Use an explicitly approved nonzero -Budget for Inspector mode.'
}
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    throw 'Python environment not found. Run the setup commands in QUICKSTART.md or supply -PythonPath for an existing Python 3.12 environment.'
}
$probe = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
try { $probe.Start() }
catch [Net.Sockets.SocketException] {
    throw "Loopback port $Port is unavailable. Use the existing workbench or choose another port with -Port."
} finally { $probe.Stop() }

$start = [Diagnostics.ProcessStartInfo]::new()
$start.FileName = (Resolve-Path -LiteralPath $PythonPath).Path
$start.WorkingDirectory = $PSScriptRoot
$start.UseShellExecute = $false
foreach ($name in 'DEEPSEEK_API_KEY','GEMINI_API_KEY','MINIMAX_API_KEY','PYTHONHOME','PYTHONPATH','PROJ_LIB','PROJ_DATA','GDAL_DATA','GDAL_DRIVER_PATH') {
    [void]$start.Environment.Remove($name)
}
$start.Environment['PROJ_NETWORK'] = 'OFF'
$start.Environment['PYTHONNOUSERSITE'] = '1'
foreach ($arg in '-B','-u','server.py') {
    $start.ArgumentList.Add($arg)
}
if ($Mode -eq 'Inspector') {
    foreach ($arg in '--inspector','--port',[string]$Port,'--budget',[string]$Budget) {
        $start.ArgumentList.Add($arg)
    }
    if ($Mock) { $start.ArgumentList.Add('--mock') }
} else {
    foreach ($arg in '--port',[string]$Port,'--mapping-provider','deepseek') {
        $start.ArgumentList.Add($arg)
    }
}
if ($LiveAI -or ($Mode -eq 'Inspector' -and $Budget -and -not $Mock)) {
    $credential = [Environment]::GetEnvironmentVariable('DEEPSEEK_API_KEY','Process')
    if (-not $credential) {
        throw 'Live AI requires DEEPSEEK_API_KEY in this PowerShell session. See QUICKSTART.md for hidden input.'
    }
    $start.Environment['DEEPSEEK_API_KEY'] = $credential
    Remove-Variable credential
    if ($LiveAI) { $start.ArgumentList.Add('--live-planner') }
}
if ($Mode -eq 'Inspector') { Write-Host "$Mode · http://127.0.0.1:$Port/home" } else { Write-Host "$Mode · http://127.0.0.1:$Port/" }
Write-Host 'Keep this terminal open. Press Ctrl+C here to stop the local service.'
try {
    $process = [Diagnostics.Process]::Start($start)
} finally {
    [void]$start.Environment.Remove('DEEPSEEK_API_KEY')
}
try {
    $process.WaitForExit()
    if ($process.ExitCode -ne 0) {
        throw "The local service exited with code $($process.ExitCode). Check the error above and the Python 3.12 setup in QUICKSTART.md."
    }
} finally {
    $process.Dispose()
}
