[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8783,
    [string]$PythonPath = (Join-Path $PSScriptRoot '.venv/Scripts/python.exe'),
    [switch]$LiveAI
)

$ErrorActionPreference = 'Stop'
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
foreach ($arg in '-B','-u','server.py','--port',[string]$Port,'--mapping-provider','deepseek') {
    $start.ArgumentList.Add($arg)
}
if ($LiveAI) {
    $credential = [Environment]::GetEnvironmentVariable('DEEPSEEK_API_KEY','Process')
    if (-not $credential) {
        throw 'Live AI requires DEEPSEEK_API_KEY in this PowerShell session. See QUICKSTART.md for hidden input.'
    }
    $start.Environment['DEEPSEEK_API_KEY'] = $credential
    Remove-Variable credential
    $start.ArgumentList.Add('--live-planner')
    Write-Host "Live AI Demo · one approval-gated planning request · http://127.0.0.1:$Port/"
} else {
    Write-Host "Offline Demo · http://127.0.0.1:$Port/"
}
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
