$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$PythonLauncher = Get-Command py -ErrorAction SilentlyContinue
if (-not $PythonLauncher) {
    throw 'Python launcher "py" was not found. Install Python 3.12 or 3.13 with the Windows Python launcher, then rerun npm.cmd run setup.'
}

$SelectedPython = $null
try {
    & py -3.13 --version 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $SelectedPython = '3.13' }
} catch {
    $SelectedPython = $null
}

if (-not $SelectedPython) {
    try {
        & py -3.12 --version 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { $SelectedPython = '3.12' }
    } catch {
        $SelectedPython = $null
    }
}

if (-not $SelectedPython) {
    throw 'Neither Python 3.13 nor Python 3.12 was found through the py launcher. Install Python 3.13 or 3.12, then rerun npm.cmd run setup.'
}
Write-Host "Using Python $SelectedPython to create backend\.venv."

$VenvPython = Join-Path $ProjectRoot 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $VenvPython)) {
    & py -$SelectedPython -m venv (Join-Path $ProjectRoot 'backend\.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Creating backend\.venv failed.' }
}
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Upgrading pip in backend\.venv failed.' }
& $VenvPython -m pip install -e (Join-Path $ProjectRoot 'backend[dev]')
if ($LASTEXITCODE -ne 0) { throw 'Installing backend dependencies failed.' }

& npm.cmd install
if ($LASTEXITCODE -ne 0) { throw 'Installing root npm dependencies failed.' }
& npm.cmd --prefix frontend install
if ($LASTEXITCODE -ne 0) { throw 'Installing frontend npm dependencies failed.' }
Write-Host "Setup complete using Python $SelectedPython. Start both servers with: npm.cmd run dev"
