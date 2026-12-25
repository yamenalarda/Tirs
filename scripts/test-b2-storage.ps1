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
        $status = $null
        if ($_.Exception.Response) {
            try { $status = [int]$_.Exception.Response.StatusCode } catch { }
        }
        throw "Login failed (HTTP $status). Check the email, password, and account status; no credentials were printed."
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
    try {
        $result = Invoke-RestMethod -Method Post -Uri "$ApiBase/api/v1/admin/storage/diagnostics" -Headers $headers -TimeoutSec 180
    }
    catch {
        $status = $null
        $detail = $null
        if ($_.Exception.Response) {
            try {
                $status = [int]$_.Exception.Response.StatusCode
                $stream = $_.Exception.Response.GetResponseStream()
                if ($stream) {
                    $reader = New-Object System.IO.StreamReader($stream)
                    $body = $reader.ReadToEnd()
                    $reader.Dispose()
                    if ($body) {
                        try { $detail = ($body | ConvertFrom-Json).detail } catch { }
                    }
                }
            } catch { }
        }
        if ($detail) {
            throw "Storage diagnostic failed (HTTP $status): $detail"
        }
        throw "Storage diagnostic failed (HTTP $status). Inspect the backend logs; no credentials were printed."
    }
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
