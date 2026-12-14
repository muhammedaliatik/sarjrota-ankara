param([switch]$Canli)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $projectPython) {
    $python = $projectPython
} else {
    $candidates = @((Get-Command python -ErrorAction SilentlyContinue | ForEach-Object Source))
    $candidates += @(Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs\Python') -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' })
    $python = $candidates | Where-Object { $_ -and $_ -notlike '*WindowsApps*' -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
    if (!$python) { throw 'Python 3.10 veya daha yeni bir sürüm gerekli.' }
}

& $python -c "import importlib.util as u,sys; sys.exit(0 if u.find_spec('fastapi') and u.find_spec('uvicorn') else 1)"
if ($LASTEXITCODE -ne 0) {
    & $python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python sanal ortamı oluşturulamadı.' }
    $python = $projectPython
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Python bağımlılıkları kurulamadı.' }
}

Push-Location frontend
try {
    if (!(Test-Path -LiteralPath 'node_modules\vite')) {
        npm.cmd ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw 'React bağımlılıkları kurulamadı.' }
    }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Arayüz derlenemedi.' }
} finally {
    Pop-Location
}

$removeSessionKey = $false
try {
    if ($Canli -and [string]::IsNullOrWhiteSpace($env:OCM_API_KEY)) {
        $secureKey = Read-Host 'Open Charge Map API anahtarı' -AsSecureString
        try {
            if (!$secureKey.Length) { throw 'Canlı veri için Open Charge Map anahtarı gerekli.' }
            $env:OCM_API_KEY = [System.Net.NetworkCredential]::new('', $secureKey).Password.Trim()
            $removeSessionKey = $true
        } finally {
            $secureKey.Dispose()
        }
    }
    Write-Host 'ŞarjRota: http://127.0.0.1:8000'
    & $python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
} finally {
    if ($removeSessionKey) { Remove-Item Env:OCM_API_KEY -ErrorAction SilentlyContinue }
}
