function Set-TirsPostgresEnvironment {
    [CmdletBinding()]
    param([Parameter(Mandatory=$true)][string]$Prompt)

    $secure = Read-Host $Prompt -AsSecureString
    $pointer = [IntPtr]::Zero
    $connectionString = $null
    $password = $null
    try {
        $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        $connectionString = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
        $uri = [Uri]$connectionString
        if ($uri.Scheme -notin @("postgres", "postgresql") -or -not $uri.UserInfo -or -not $uri.AbsolutePath.Trim("/")) {
            throw "Expected a PostgreSQL URI with username, password, host, and database."
        }
        $separator = $uri.UserInfo.IndexOf(":")
        if ($separator -lt 1) { throw "The PostgreSQL URI must include a username and password." }
        $username = [Uri]::UnescapeDataString($uri.UserInfo.Substring(0, $separator))
        $password = [Uri]::UnescapeDataString($uri.UserInfo.Substring($separator + 1))
        if (-not $username -or -not $password) { throw "The PostgreSQL URI credentials are incomplete." }

        $env:PGPASSWORD = $password
        $sslMode = "require"
        if ($uri.Query -match "(?:\?|&)sslmode=([^&]+)") {
            $sslMode = [Uri]::UnescapeDataString($Matches[1])
        }
        $env:PGSSLMODE = $sslMode

        return [pscustomobject]@{
            Host = $uri.Host
            Port = if ($uri.IsDefaultPort) { 5432 } else { $uri.Port }
            Username = $username
            Database = [Uri]::UnescapeDataString($uri.AbsolutePath.TrimStart("/"))
        }
    }
    finally {
        if ($pointer -ne [IntPtr]::Zero) {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
        }
        if ($secure) { $secure.Dispose() }
        $connectionString = $null
        $password = $null
    }
}

function Clear-TirsPostgresEnvironment {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:PGSSLMODE -ErrorAction SilentlyContinue
}
