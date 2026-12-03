# Use when the live admin answers "Server Error (500)" because the Supabase
# database password changed, and the vercel tool is not installed on this
# computer (update-production-database-password.ps1 needs that tool).
#
# It asks for the database password, checks that the database accepts it,
# and then puts the complete database address on the clipboard, ready to
# paste into the DATABASE_URL setting of the angelcare-api project on
# vercel.com. The address is never shown on screen or written to a file,
# and the clipboard is cleared at the end. It changes nothing by itself.
#
# Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File "E:\Git-ACT\angelcare\ops\copy-production-database-address.ps1"

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\api")

$secure = Read-Host -AsSecureString "Supabase database password (paste with right-click)"
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $pw = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
if (-not $pw -or $pw.Length -lt 4) {
    $pw = $null
    Write-Host "`nOnly a character or two was entered, so the paste did not work. Nothing was copied." -ForegroundColor Yellow
    Write-Host "Copy the password again, run this again, and paste with a right-click (not Ctrl+V)." -ForegroundColor Yellow
    exit 1
}

$enc = [uri]::EscapeDataString($pw)
# Transaction-mode pooler (port 6543): what the live app uses (ADR 0011).
$url = "postgresql://postgres.ngdxyafqvwxejpxucexh:$enc@aws-0-us-west-2.pooler.supabase.com:6543/postgres"
$pw = $null; $enc = $null

Write-Host "`nChecking the password with the database (up to 20 seconds)..." -ForegroundColor Cyan
# The address reaches Python through the environment, never the command
# line, and Python prints only the kind of failure: nothing secret, and no
# error stream for Windows PowerShell 5.1 to stop on.
$check = @'
import os, sys
try:
    import psycopg
    psycopg.connect(os.environ['ANGELCARE_CHECK_URL'], connect_timeout=15, prepare_threshold=None).close()
except Exception as exc:
    said = str(exc)
    if 'password authentication failed' in said or 'SASL' in said:
        sys.exit(2)
    print(type(exc).__name__)
    sys.exit(3)
'@
$env:ANGELCARE_CHECK_URL = $url
try {
    $kind = & .venv\Scripts\python.exe -c $check
    $result = $LASTEXITCODE
}
finally { Remove-Item Env:ANGELCARE_CHECK_URL -ErrorAction SilentlyContinue }

if ($result -eq 2) {
    $url = $null
    Write-Host "The database did NOT accept this password. Nothing was copied." -ForegroundColor Yellow
    Write-Host "Copy it again from where it is saved and run this again. Do not reset it again without asking first." -ForegroundColor Yellow
    exit 1
}
if ($result -ne 0) {
    $url = $null
    Write-Host "The database could not be reached from this computer ($kind). Nothing was copied." -ForegroundColor Yellow
    Write-Host "Check the internet connection and run this again." -ForegroundColor Yellow
    exit 1
}

Set-Clipboard -Value $url
$url = $null
Write-Host "The database accepted the password." -ForegroundColor Green
Write-Host "`nThe database address is now on the clipboard. Paste it in ONE place only:" -ForegroundColor Cyan
Write-Host "  1. Open vercel.com and open the project named angelcare-api (the admin, not the website)."
Write-Host "  2. Settings > Environment Variables. Find DATABASE_URL, press its three dots, then Edit."
Write-Host "  3. Click in the Value box, press Ctrl+A, then Ctrl+V, then Save."
Write-Host "  4. Deployments > the top row > its three dots > Redeploy > Redeploy. Wait about a minute."
Write-Host "Do not paste it into a chat, an email or a document.`n" -ForegroundColor Yellow

[void](Read-Host "When it is saved in Vercel, come back here and press Enter (this clears the clipboard)")
Set-Clipboard -Value " "
try {
    # Also empties the Windows clipboard history (Win+V) when that is switched on.
    [void][Windows.ApplicationModel.DataTransfer.Clipboard, Windows.ApplicationModel.DataTransfer, ContentType = WindowsRuntime]
    [Windows.ApplicationModel.DataTransfer.Clipboard]::ClearHistory() | Out-Null
}
catch { }
Write-Host "Clipboard cleared. Done." -ForegroundColor Green
