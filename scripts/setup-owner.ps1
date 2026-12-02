param(
    [string]$OwnerKey = (Join-Path $env:USERPROFILE 'creatoros-owner.pem'),
    [switch]$Check
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
Set-Location (Split-Path -Parent $PSScriptRoot)
$clipPython = '.\.venv\Scripts\python.exe'
$clipCaPath = '.\logs\.dashboard-tls\ca.pem'
$clipTlsPath = '.\logs\.dashboard-tls\server.pem'
$clipOwnerAnchor = '.\data\approval-owner.pem'

if ($Check) {
    [pscustomobject]@{
        PythonEnvironment = Test-Path -LiteralPath $clipPython -PathType Leaf
        WorkspaceConfig = Test-Path -LiteralPath '.\config.json' -PathType Leaf
        BrowserBuild = Test-Path -LiteralPath '.\dashboard\web\dist\index.html' -PathType Leaf
        OwnerEnrolled = Test-Path -LiteralPath $clipOwnerAnchor -PathType Leaf
        OwnerKeyAvailable = Test-Path -LiteralPath $OwnerKey -PathType Leaf
        CertificateReady = ((Test-Path -LiteralPath $clipCaPath -PathType Leaf) -and
                            (Test-Path -LiteralPath $clipTlsPath -PathType Leaf))
    } | ConvertTo-Json -Compress
    return
}

Write-Host "1/4  Prepare ClipCrop"
if (-not (Test-Path -LiteralPath $clipPython -PathType Leaf) -or -not (Test-Path -LiteralPath '.\config.json' -PathType Leaf)) {
    & '.\scripts\setup.bat'
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
& $clipPython -m creatoros doctor
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $clipPython -c "from importlib.util import find_spec; raise SystemExit(not all(find_spec(name) for name in ('fastapi', 'uvicorn')))"
if ($LASTEXITCODE -ne 0) {
    & $clipPython -m pip install -e '.[api]'
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if (-not (Test-Path -LiteralPath '.\dashboard\web\dist\index.html' -PathType Leaf)) {
    npm.cmd --prefix dashboard/web ci
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    npm.cmd --prefix dashboard/web run build
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "2/4  Enroll or locate the owner key"
if (-not (Test-Path -LiteralPath $clipOwnerAnchor -PathType Leaf)) {
    Write-Host 'When prompted, type EO and choose a private passphrase.'
    & $clipPython -m creatoros approval enroll-owner --key $OwnerKey
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} elseif (-not (Test-Path -LiteralPath $OwnerKey -PathType Leaf)) {
    throw 'This workspace already has an owner. Run setup-owner.ps1 with -OwnerKey pointing to its existing encrypted private key.'
}

Write-Host "3/4  Verify local HTTPS trust"
if (-not (Test-Path -LiteralPath $clipCaPath -PathType Leaf) -and -not (Test-Path -LiteralPath $clipTlsPath -PathType Leaf)) {
    & $clipPython -m creatoros.dashboard init-tls
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
if (-not (Test-Path -LiteralPath $clipCaPath -PathType Leaf) -or -not (Test-Path -LiteralPath $clipTlsPath -PathType Leaf)) {
    throw 'The local certificate pair is incomplete. See dashboard/README.md for certificate setup.'
}
$clipCert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new((Resolve-Path $clipCaPath).Path)
if (-not (Test-Path -LiteralPath "Cert:/CurrentUser/Root/$($clipCert.Thumbprint)")) {
    $clipHash = [System.Security.Cryptography.SHA256]::Create()
    try { $clipFingerprint = [BitConverter]::ToString($clipHash.ComputeHash($clipCert.RawData)).Replace('-', '').ToLowerInvariant() }
    finally { $clipHash.Dispose() }
    Write-Host "Local CA SHA-256 $clipFingerprint"
    Write-Host 'This adds the displayed local certificate to your Windows Current User Trusted Root store.'
    if ((Read-Host 'Type TRUST after verifying the certificate') -cne 'TRUST') {
        Write-Host 'HTTPS trust setup paused. Run this script again when ready.'
        return
    }
    certutil.exe -user -addstore Root (Resolve-Path $clipCaPath).Path
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$clipConfig = Get-Content -LiteralPath '.\config.json' -Raw | ConvertFrom-Json
$clipPort = $clipConfig.dashboard.api_port
if ($null -eq $clipPort) { $clipPort = 8420 }
Write-Host "4/4  Open https://127.0.0.1:$clipPort and unlock with your owner passphrase."
& $clipPython -m creatoros.dashboard serve --owner-key $OwnerKey
exit $LASTEXITCODE
