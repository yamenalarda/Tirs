param(
    [string]$ApiBase = "https://tirs-api-z3lj.onrender.com"
)

$ErrorActionPreference = "Stop"
$ApiBase = $ApiBase.TrimEnd("/")

$email = Read-Host "Administrator email"
$securePassword = Read-Host "Administrator password" -AsSecureString
$bstr = [IntPtr]::Zero
$login = $null
$accessToken = $null
$headers = $null

try {
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
    $passwordPlain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    $loginBody = @{ email = $email; password = $passwordPlain } | ConvertTo-Json -Compress

    try {
        $login = Invoke-RestMethod -Method Post -Uri "$ApiBase/api/v1/auth/login" -ContentType "application/json" -Body $loginBody -TimeoutSec 180
    }
    catch {
        throw "Login failed. Check the email, password, and account status; no credentials were printed."
    }
}
finally {
    $passwordPlain = $null
    $loginBody = $null
    if ($bstr -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
    if ($securePassword) {
        $securePassword.Dispose()
    }
}

if (-not $login -or -not $login.access_token) {
    throw "The API did not return an access token."
}
if ($login.user.role -ne "admin") {
    $login = $null
    throw "This account is not an administrator. Complete the first-admin bootstrap workflow first."
}

$accessToken = $login.access_token
$headers = @{ Authorization = "Bearer $accessToken" }
$login = $null

try {
    Write-Host "Running private Backblaze B2 storage diagnostic..."
    $result = Invoke-RestMethod -Method Post -Uri "$ApiBase/api/v1/admin/storage/diagnostics" -Headers $headers -TimeoutSec 180
    $result | ConvertTo-Json -Depth 5

    $checks = $result.checks
    $passed = $result.status -eq "passed" -and
        $checks.upload -eq $true -and
        $checks.read_back_match -eq $true -and
        $checks.anonymous_access_denied -eq $true -and
        $checks.delete -eq $true

    if (-not $passed) {
        throw "The storage diagnostic did not pass every check. Do not upload manuscript images yet."
    }

    Write-Host "All four B2 checks passed."
}
finally {
    $accessToken = $null
    if ($headers) {
        $headers.Clear()
    }
    $headers = $null
}
