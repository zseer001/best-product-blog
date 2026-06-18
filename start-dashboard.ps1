$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$python = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if (-not $python) {
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
}
if (-not $python) {
    throw "Python was not found."
}

$script = Join-Path $Root "scripts\dashboard.py"
Start-Process -FilePath $python.Source -ArgumentList @($script, "--open") -WorkingDirectory $Root -WindowStyle Hidden
