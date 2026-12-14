# Exercise the release gate on real Windows binaries without signing credentials.
$ErrorActionPreference = 'Stop'
$verify = Join-Path $PSScriptRoot 'verify_signature.ps1'
$python = 'build\windows\python.exe'
& $verify -Path $python -Publisher 'Python Software Foundation'

function Assert-Rejected($Path, $ExpectedError) {
    try {
        & $verify -Path $Path -Publisher 'Unexpected publisher'
    } catch {
        if ($_.Exception.Message.StartsWith($ExpectedError)) { return }
        throw
    }
    throw "Verification unexpectedly accepted $Path"
}
Assert-Rejected $python 'Unexpected publisher for'
$installer = Get-Item 'dist\HiringTrendTracker-Setup-x64.exe'
Assert-Rejected $installer.FullName 'Invalid Authenticode signature for'
$info = $installer.VersionInfo
if ($info.ProductName -cne 'Hiring Trend Tracker' -or
    $info.OriginalFilename -cne $installer.Name -or
    !$info.ProductVersion -or $info.ProductVersion -cne $info.FileVersion) {
    throw 'Installer identity or version metadata mismatch'
}
