# Reject an unsigned, untrusted, untimestamped or unexpected publisher before release.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Path,
    [Parameter(Mandatory)][string]$Publisher
)
$ErrorActionPreference = 'Stop'
$signature = Get-AuthenticodeSignature -LiteralPath $Path
if ($signature.Status -ne 'Valid' -or $signature.SignatureType -ne 'Authenticode') {
    throw "Invalid Authenticode signature for $Path ($($signature.Status))"
}
if (!$signature.TimeStamperCertificate) {
    throw "Missing timestamp for $Path"
}
$name = $signature.SignerCertificate.GetNameInfo(
    [System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false
)
if ($name -cne $Publisher) {
    throw "Unexpected publisher for $Path ($name)"
}
Write-Host "Verified $Path signed by $name"
