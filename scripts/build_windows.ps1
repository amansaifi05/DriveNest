# Builds dist-installer\DriveNestSetup.exe on 64-bit Windows.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Set-Location (Split-Path -Parent $PSScriptRoot)

function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed." } }

$iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
  $iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) { throw "Install Inno Setup 6.3 or newer first." }

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"; Check "Python 3.11+ check"
python -m venv .venv; Check "venv"
$Py = ".\.venv\Scripts\python.exe"
& $Py -m pip install -r requirements-dev.txt; Check "pip install"
& $Py -m pytest -q; Check "Unit tests"

# Rclone: official release, verified against its published SHA256 list.
New-Item -ItemType Directory -Force dependencies\stage, dependencies\rclone | Out-Null
$version = ((Invoke-RestMethod "https://downloads.rclone.org/version.txt").Trim() -split " ")[-1]
$name = "rclone-$version-windows-amd64.zip"
$zip = "dependencies\stage\$name"
Invoke-WebRequest "https://downloads.rclone.org/$version/$name" -OutFile $zip -UseBasicParsing
$sums = (Invoke-WebRequest "https://downloads.rclone.org/$version/SHA256SUMS" -UseBasicParsing).Content
if ($sums -is [byte[]]) { $sums = [Text.Encoding]::UTF8.GetString($sums) }
$match = [regex]::Match($sums, "([0-9a-fA-F]{64})\s+$([regex]::Escape($name))")
if (-not $match.Success) { throw "No checksum found for $name." }
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $match.Groups[1].Value) { throw "Rclone checksum mismatch." }
Expand-Archive $zip dependencies\stage\rclone -Force
$exe = Get-ChildItem dependencies\stage\rclone -Filter rclone.exe -Recurse | Select-Object -First 1
Copy-Item $exe.FullName dependencies\rclone\rclone.exe -Force

# WinFsp: official MSI, which must carry a valid Authenticode signature.
$headers = @{ "User-Agent" = "DriveNest-build" }
if ($env:GITHUB_TOKEN) { $headers["Authorization"] = "Bearer $env:GITHUB_TOKEN" }
$release = Invoke-RestMethod "https://api.github.com/repos/winfsp/winfsp/releases/latest" -Headers $headers
$asset = $release.assets | Where-Object { $_.name -match '^winfsp-.*\.msi$' } | Select-Object -First 1
if (-not $asset) { throw "No WinFsp MSI in the latest release." }
$msi = "dependencies\stage\winfsp-x64.msi"
Invoke-WebRequest $asset.browser_download_url -OutFile $msi -UseBasicParsing
$signature = Get-AuthenticodeSignature $msi
if ($signature.Status -ne "Valid") { throw "WinFsp signature is not valid: $($signature.Status)" }
Write-Host "WinFsp signed by: $($signature.SignerCertificate.Subject)"

# License files for everything that is shipped.
Invoke-WebRequest "https://raw.githubusercontent.com/rclone/rclone/$version/COPYING" -OutFile THIRD_PARTY_LICENSES\Rclone.txt -UseBasicParsing
Invoke-WebRequest "https://raw.githubusercontent.com/winfsp/winfsp/$($release.tag_name)/License.txt" -OutFile THIRD_PARTY_LICENSES\WinFsp.txt -UseBasicParsing
$base = (& $Py -c "import sys; print(sys.base_prefix)").Trim()
Copy-Item "$base\LICENSE.txt" THIRD_PARTY_LICENSES\Python.txt

# DriveNest's own Google client ID, if provided (GitHub secrets or local environment variables).
$oauth = @()
Remove-Item resources\oauth -Recurse -Force -ErrorAction SilentlyContinue
if ($env:DRIVENEST_GOOGLE_CLIENT_ID -and $env:DRIVENEST_GOOGLE_CLIENT_SECRET) {
  New-Item -ItemType Directory -Force resources\oauth | Out-Null
  @{ client_id = $env:DRIVENEST_GOOGLE_CLIENT_ID; client_secret = $env:DRIVENEST_GOOGLE_CLIENT_SECRET } |
    ConvertTo-Json | Set-Content resources\oauth\google.json -Encoding ascii
  $oauth = @("--add-data", "resources\oauth;resources\oauth")
  Write-Host "Google client ID: included"
} else { Write-Host "Google client ID: NOT included (rclone's shared ID will be offered)" }

foreach ($d in "build", "dist") { if (Test-Path $d) { Remove-Item $d -Recurse -Force } }
& $Py -m PyInstaller --noconfirm --clean --windowed --onedir --name DriveNest --paths . `
  --icon resources\icons\drivenest.ico --add-data "resources\icons;resources\icons" --add-data "resources\providers;resources\providers" @oauth app\main.py
Check "PyInstaller"
New-Item -ItemType Directory -Force dist\DriveNest\dependencies\rclone | Out-Null
Copy-Item dependencies\rclone\rclone.exe dist\DriveNest\dependencies\rclone\ -Force

# The packaged app must be able to start before it is put in an installer.
$test = Start-Process dist\DriveNest\DriveNest.exe -ArgumentList "--selftest" -PassThru
if (-not $test.WaitForExit(60000)) { $test.Kill(); throw "Self-test timed out." }
if ($test.ExitCode -ne 0) { throw "Self-test failed with code $($test.ExitCode). Close any running DriveNest." }

& $iscc installer\setup.iss; Check "Inno Setup"
Get-FileHash dist-installer\DriveNestSetup.exe -Algorithm SHA256 | Format-List
Write-Host "Installer created: dist-installer\DriveNestSetup.exe" -ForegroundColor Green
