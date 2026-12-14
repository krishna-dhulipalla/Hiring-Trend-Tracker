# Code signing policy

Hiring Trend Tracker supports SignPath Foundation as a release signing provider. This option requires Foundation approval before use. The following attribution applies only to releases signed through that program.

> Free code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

The release notes identify the actual publisher for each signed release. An Azure-signed release uses the publisher's own verified identity. Local builds and Actions previews are unsigned.

## Responsibilities

| Role | Maintainer |
| --- | --- |
| Author and committer | [Krishna Vamsi Dhulipalla](https://github.com/krishna-dhulipalla) |
| Reviewer for outside contributions | [Krishna Vamsi Dhulipalla](https://github.com/krishna-dhulipalla) |
| Release and signing approver | [Krishna Vamsi Dhulipalla](https://github.com/krishna-dhulipalla) |

The maintainer reviews outside contributions, including build scripts and dependency changes, before merging. Each SignPath release requires manual approval against the reviewed commit and the output of the GitHub-hosted Windows build. The signing policy must restrict signing to the project's installer. All team members must use multi-factor authentication on GitHub and SignPath.

See the [privacy policy](../PRIVACY.md), [Windows downloads](download.md) and [release guide](windows-releases.md).
