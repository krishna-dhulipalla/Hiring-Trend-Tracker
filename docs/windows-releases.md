# Publish a signed Windows installer

Use this process for public releases of Hiring Trend Tracker. Pull requests, pushes and manual runs with publishing unchecked produce unsigned review builds. Signing is a separate manual step after merge. A valid signature identifies the publisher. Windows can still warn about a new download while it builds reputation.

## One-time configuration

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

## Cut a release

1. Review the merged commit on `master`. Open [Actions → Windows desktop](https://github.com/krishna-dhulipalla/Hiring-Trend-Tracker/actions/workflows/windows.yml), select **Run workflow**, choose `master`, check **Sign and publish a Windows release from master**, and run. Approve the environment deployment if required.
2. The build job tests the app and installs the unsigned EXE on Windows. The signing job checks the downloaded artifact against its build hash, signs that exact installer with SHA-256 and an RFC 3161 timestamp, and checks Windows trust, publisher and timestamp. Signing changes the hash, so the release checksum is generated afterwards.
3. The publish job checks the signed files again and creates a GitHub release tagged `windows-build-<run number>` at the tested commit. It attaches the EXE and `.exe.sha256` separately and marks the release as latest. Only the publish job has repository write access. Only the signing job requests an Azure identity.
4. From the [README](../README.md#download-for-windows), download both assets and [verify them in PowerShell](../README.md#verify-a-release-in-powershell). Confirm the publisher matches the approved profile. GitHub's automatic source archives do not contain the installer.

If configuration, signing or verification fails, fix the reported problem before starting a fresh run. Never substitute the unsigned preview for a release. Keep the asset name `HiringTrendTracker-Setup-x64.exe` stable so the README download continues to work.
