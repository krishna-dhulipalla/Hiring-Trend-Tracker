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
Assert-Rejected 'dist\HiringTrendTracker-Setup-x64.exe' 'Invalid Authenticode signature for'
