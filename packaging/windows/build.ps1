# Membangun installer Windows Uang Pengiriman.
# Hasil: packaging\windows\dist\UangPengiriman-Setup.exe
$ErrorActionPreference = "Stop"

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = (Resolve-Path (Join-Path $Here "..\..")).Path
$Cache = Join-Path $Here "cache"
$Payload = Join-Path $Here "dist\payload"
$PythonVersion = "3.12.10"
$PostgresVersions = @("16.10-1", "16.9-1", "16.8-1", "16.6-1", "16.4-1")

function Get-File([string]$Url, [string]$Destination) {
    if (Test-Path $Destination) {
        Write-Host "Sudah ada: $Destination"
        return
    }
    Write-Host "Mengunduh $Url"
    $parent = Split-Path -Parent $Destination
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    & curl.exe -L --fail --retry 3 -o $Destination $Url
    if ($LASTEXITCODE -ne 0) {
        if (Test-Path $Destination) { Remove-Item $Destination -Force }
        throw "Gagal mengunduh $Url"
    }
}

function Invoke-Robo([string]$Source, [string]$Destination, [string[]]$Extra) {
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    & robocopy $Source $Destination /E /NFL /NDL /NJH /NJS /nc /ns /np @Extra | Out-Host
    if ($LASTEXITCODE -ge 8) {
        throw "Gagal menyalin $Source"
    }
}

New-Item -ItemType Directory -Force -Path $Cache | Out-Null
if (Test-Path $Payload) {
    Remove-Item $Payload -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $Payload | Out-Null

Write-Host "==> Membangun tampilan"
Push-Location (Join-Path $Root "frontend")
if (-not (Test-Path "node_modules")) {
    npm install
}
npm run build
if ($LASTEXITCODE -ne 0) { throw "Build tampilan gagal" }
Pop-Location

Write-Host "==> Menyalin aplikasi"
$BackendDest = Join-Path $Payload "app\backend"
Invoke-Robo (Join-Path $Root "backend\app") (Join-Path $BackendDest "app") @("/XD", "__pycache__")
Invoke-Robo (Join-Path $Root "backend\data") (Join-Path $BackendDest "data") @(
    "/XF", "license.lic", ".license_state.json", ".license_bind.json", "app.db"
)
Copy-Item (Join-Path $Root "schema.sql") (Join-Path $Payload "app\schema.sql")
Invoke-Robo (Join-Path $Root "frontend\dist") (Join-Path $Payload "app\frontend\dist") @()
Copy-Item (Join-Path $Here "launcher.py") (Join-Path $Payload "launcher.py")
Copy-Item (Join-Path $Here "UangPengiriman.cmd") (Join-Path $Payload "UangPengiriman.cmd")
Copy-Item (Join-Path $Here "BACA-INI.txt") (Join-Path $Payload "BACA-INI.txt")

$forbidden = @("license.lic", ".license_state.json", ".license_bind.json", "vendor_ed25519.pem", ".env")
$leaked = Get-ChildItem $Payload -Recurse -Force -File | Where-Object { $forbidden -contains $_.Name }
if ($leaked) {
    throw "Berkas lisensi atau kunci privat ikut terkemas: $($leaked.Name -join ', ')"
}

Write-Host "==> Python bawaan"
$PythonZip = Join-Path $Cache "python-$PythonVersion-embed-amd64.zip"
Get-File "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" $PythonZip
$PythonDir = Join-Path $Payload "python"
New-Item -ItemType Directory -Force -Path $PythonDir | Out-Null
& tar.exe -xf $PythonZip -C $PythonDir
$Pth = Get-ChildItem $PythonDir -Filter "python*._pth" | Select-Object -First 1
if (-not $Pth) { throw "python embed tidak lengkap" }
$pthText = Get-Content $Pth.FullName -Raw
$pthText = $pthText -replace "#import site", "import site"
Set-Content -Path $Pth.FullName -Value $pthText -Encoding ascii
$GetPip = Join-Path $Cache "get-pip.py"
Get-File "https://bootstrap.pypa.io/get-pip.py" $GetPip
$PythonExe = Join-Path $PythonDir "python.exe"
& $PythonExe $GetPip
if ($LASTEXITCODE -ne 0) { throw "get-pip gagal" }
& $PythonExe -m pip install --no-warn-script-location -r (Join-Path $Here "requirements-customer.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install gagal" }

Write-Host "==> Database PostgreSQL bawaan"
$PostgresZip = $null
foreach ($version in $PostgresVersions) {
    $candidate = Join-Path $Cache "postgresql-$version-windows-x64-binaries.zip"
    $url = "https://get.enterprisedb.com/postgresql/postgresql-$version-windows-x64-binaries.zip"
    try {
        Get-File $url $candidate
        $PostgresZip = $candidate
        break
    } catch {
        Write-Host "Lewati $version"
    }
}
if (-not $PostgresZip) { throw "PostgreSQL binaries tidak bisa diunduh" }

$Extracted = Join-Path $Cache "pgsql-extract"
if (Test-Path $Extracted) { Remove-Item $Extracted -Recurse -Force }
New-Item -ItemType Directory -Force -Path $Extracted | Out-Null
& tar.exe -xf $PostgresZip -C $Extracted
$PgsqlSource = Join-Path $Extracted "pgsql"
if (-not (Test-Path (Join-Path $PgsqlSource "bin\postgres.exe"))) {
    throw "Isi zip PostgreSQL tidak dikenali"
}
Invoke-Robo $PgsqlSource (Join-Path $Payload "pgsql") @("/XD", "pgAdmin 4", "StackBuilder", "doc", "include")

Write-Host "==> Installer"
$Iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

if (-not $Iscc) {
    $InnoSetup = Join-Path $Cache "innosetup.exe"
    if ((Test-Path $InnoSetup) -and ((Get-Item $InnoSetup).Length -lt 1MB)) {
        Remove-Item $InnoSetup -Force
    }
    $innoUrls = @(
        "https://github.com/jrsoftware/issrc/releases/download/is-6_4_1/innosetup-6.4.1.exe",
        "https://files.jrsoftware.org/is/6/innosetup-6.3.3.exe"
    )
    foreach ($url in $innoUrls) {
        if ((Test-Path $InnoSetup) -and ((Get-Item $InnoSetup).Length -gt 1MB)) { break }
        try { Get-File $url $InnoSetup } catch { Write-Host "Lewati $url" }
    }
    if ((Test-Path $InnoSetup) -and ((Get-Item $InnoSetup).Length -gt 1MB)) {
        Start-Process -FilePath $InnoSetup -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" -Wait
    } else {
        Write-Host "Inno Setup tidak terpasang."
    }
    $Iscc = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}

Push-Location $Here
if ($Iscc) {
    & $Iscc "UangPengiriman.iss"
    if ($LASTEXITCODE -ne 0) { throw "ISCC gagal" }
    Write-Host "Installer: $(Join-Path $Here 'dist\UangPengiriman-Setup.exe')"
} else {
    $zip = Join-Path $Here "dist\UangPengiriman-portable.zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    & tar.exe -a -cf $zip -C (Join-Path $Here "dist") "payload"
    Write-Host "Inno Setup tidak ada. Paket portable: $zip"
    Write-Host "Ekstrak, lalu jalankan UangPengiriman.cmd"
}
Pop-Location
