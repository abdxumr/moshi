$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$PythonLauncher = Get-Command py -ErrorAction SilentlyContinue
if (-not $PythonLauncher) {
    throw 'Python launcher "py" was not found. Install Python 3.12 or 3.13 with the Windows Python launcher, then rerun npm.cmd run setup.'
}

$SelectedPython = $null
foreach ($Version in @('3.13', '3.12')) {
    & py -$Version --version *> $null
    if ($LASTEXITCODE -eq 0) { $SelectedPython = $Version; break }
}
if (-not $SelectedPython) {
    throw 'Python 3.13 or 3.12 was not found through the py launcher. Install one of those versions and rerun npm.cmd run setup.'
}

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
