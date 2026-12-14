# Publish Hiring Trend Tracker for Windows

The **Windows desktop** workflow builds and tests a standalone Windows x64 installer. Pull requests, ordinary pushes and the default manual option (`preview`) produce unsigned review builds. Only a manual run on `master` with an explicit signing provider can publish a stable release.

## Before applying to SignPath

[SignPath Foundation terms](https://signpath.org/terms) require an existing release in the format being submitted. A temporary CI artifact alone may be insufficient. Review the licenses of all bundled dependencies, including the WebView2 components, and confirm eligibility with the Foundation.

1. After merging, review the successful Windows workflow on the merged commit. Download the EXE and check its SHA-256 against **Record unsigned installer checksum**.
2. For a first public test release, use **GitHub Releases → Draft a new release**. Target that exact commit, attach the tested EXE and mark it as a **pre-release**. Label it **Unsigned preview**, describe what the app does and link the [Code signing policy](code-signing.md) and [privacy policy](../PRIVACY.md). Never label this a signed build or mark it latest.
3. Link that release from the [download page](download.md). Use the public download and privacy pages in the application. Describe only measured usage. Once approved, update the download page to reflect actual signing status.

## SignPath Foundation

After approval, follow [SignPath's GitHub integration guide](https://docs.signpath.io/trusted-build-systems/github). Enable MFA for GitHub and SignPath. Link the GitHub.com trusted build system to this repository and restrict the policy to the reviewed Windows workflow on `master`, GitHub-hosted runners and a human approver for every signing request.

Configure the default artifact as a single PE installer with Authenticode signing and timestamping. The workflow uses the direct artifact ID with `archive: false` and `skip-decompress: true`. Restrict the original filename to `HiringTrendTracker-Setup-x64.exe`, product name to `Hiring Trend Tracker` and product version to the approved installer version. Check the metadata in `packaging/installer.nsi` for each release.

Create a GitHub environment called `signpath-release`, allow deployments only from the **branch** `master` and add a reviewer where available. Set the following values in that environment only.

| Kind | Name | Value |
| --- | --- | --- |
| Secret | `SIGNPATH_API_TOKEN` | Token with submitter rights only, separate from the approver |
| Variable | `SIGNPATH_ORGANIZATION_ID` | Assigned SignPath organization ID |
| Variable | `SIGNPATH_PROJECT_SLUG` | Approved project slug |
| Variable | `SIGNPATH_SIGNING_POLICY_SLUG` | Release policy with manual approval |
| Variable | `SIGNING_PUBLISHER` | Expected signer common name from the approved profile, typically `SignPath Foundation` |

## Optional Azure Artifact Signing

Azure uses a separate environment and identity. Skip this section when using SignPath.

1. Follow [Microsoft's Artifact Signing setup](https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart) to create a signing account, complete identity validation and create a **Public Trust** certificate profile. Check eligibility and pricing first. A test profile is unsuitable for public distribution.
2. In **GitHub → Settings → Environments**, create `windows-release`. Restrict deployments to the selected **branch** `master` only. Add a required reviewer if available. Protect `master` and review changes to the workflow, installer and dependencies before publishing.
3. Create a dedicated Microsoft Entra app registration. Use [workload identity federation](https://github.com/Azure/artifact-signing-action/blob/v2.0.0/docs/OIDC.md) for the GitHub **Environment** entity, with the values below. Assign the app's service principal **Artifact Signing Certificate Profile Signer** at the scope of this certificate profile. No private key, PFX or client secret goes into GitHub.

| Federated credential | Value |
| --- | --- |
| Issuer | `https://token.actions.githubusercontent.com` |
| Subject | `repo:krishna-dhulipalla/Hiring-Trend-Tracker:environment:windows-release` |
| Audience | `api://AzureADTokenExchange` |

Create the following **environment variables** under `windows-release` in GitHub.

| Variable | Value |
| --- | --- |
| `AZURE_CLIENT_ID` | Entra application (client) ID |
| `AZURE_TENANT_ID` | Directory (tenant) ID |
| `AZURE_SUBSCRIPTION_ID` | Subscription containing the signing account |
| `SIGNING_ENDPOINT` | Account region URL from Azure, for example `https://eus.codesigning.azure.net/` |
| `SIGNING_ACCOUNT` | Artifact Signing account name |
| `SIGNING_PROFILE` | Public Trust certificate profile name |
| `SIGNING_PUBLISHER` | Exact certificate subject common name (CN), including capitalization, without the `CN=` prefix |

## Publish a stable release

1. Open [Actions → Windows desktop](https://github.com/krishna-dhulipalla/Hiring-Trend-Tracker/actions/workflows/windows.yml). Choose **Run workflow** on `master` and select `signpath` or `azure`. Check that the selected commit is the intended release.
2. Approve the environment deployment if required. For SignPath, inspect the signing request in SignPath and approve it within 30 minutes only if the commit, build and artifact are correct. A denial, timeout, missing configuration or verification failure stops publication. There is no automatic fallback.
3. Both providers use the installer from the tested build. Windows verifies trust, the expected publisher and timestamp before computing the signed file's SHA-256. The publish job rechecks the hash and signature, then creates a GitHub release tagged `windows-build-<run number>` with the EXE, checksum and policy link. Only this job can write releases.
4. [Download both assets](download.md) and verify them in PowerShell. Compare the displayed publisher with the expected identity.

```powershell
$file = '.\HiringTrendTracker-Setup-x64.exe'
$expected = ((Get-Content "$file.sha256" -Raw) -split '\s+')[0]
if ((Get-FileHash $file -Algorithm SHA256).Hash -ne $expected) { throw 'Checksum mismatch' }
$sig = Get-AuthenticodeSignature $file
if ($sig.Status -ne 'Valid' -or !$sig.TimeStamperCertificate) { throw 'Invalid signature or missing timestamp' }
$sig.SignerCertificate.Subject
```
