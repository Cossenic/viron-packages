# Viron Packages

Official XBPS binary package repositories for Viron OS.

## Distribution channels

### Viron OS Edge

- URL: https://cossenic.github.io/viron-packages
- Architecture: x86_64-musl
- Repository path: `x86_64-musl/`
- Branch: `main`
- Edition ID: `01`
- Policy: rolling updates

The existing repository path and URL are retained for compatibility.

### Viron OS Enterprise

- Edition ID: `02`

Enterprise uses independently maintained long-term-supported baselines.

Each baseline has three logical repositories:

- `base`: frozen operating-system package baseline.
- `security`: validated security updates requiring administrator approval.
- `apps`: curated Viron application releases.

Enterprise manifests record package versions, revisions, checksums,
source information, dependencies, and support status.

A planning manifest does not indicate that a baseline has been released.

## Viron package versioning

All Viron packages use the following XBPS-compatible version format:

    YY.MM.EDITION_ID.APPLICATION_VERSION_REVISION

The components are:

| Component | Meaning |
|---|---|
| `YY` | Two-digit release year |
| `MM` | Two-digit release month |
| `EDITION_ID` | Permanent distribution edition identifier |
| `APPLICATION_VERSION` | Actual application or package version |
| `REVISION` | XBPS package revision, following `_` |

Permanent edition identifiers:

| Distribution | Edition ID |
|---|---:|
| Viron OS Edge | `01` |
| Viron OS Enterprise | `02` |

Examples:

    26.12.01.2.1_1
    26.12.02.2.1_1
    27.01.01.2.2_1

The first example identifies an Edge package from December 2026,
application version 2.1, XBPS revision 1.

The second identifies an Enterprise package from December 2026,
application version 2.1, XBPS revision 1.

The third identifies an Edge package from January 2027,
application version 2.2, XBPS revision 1.

The edition identifiers are permanent and do not increment with monthly
releases. The application version remains the actual application version;
it is not replaced by the distribution release number.

XBPS compares the complete version string. Consequently, edition 02
sorts newer than edition 01 when the other components are equal.
Edge and Enterprise must therefore remain separate upgrade channels.
An installation must not use the other edition's repository as an upgrade
source.

The package promotion tool validates the package filename's version and
checks that its edition identifier matches the selected repository.

## Package source and builds

The Viron Void packaging tree is the authoritative package template source.
Edge and Enterprise use the same package templates and build infrastructure.

Local staging repositories:

- `viron-edge`
- `viron-enterprise-E1`

Build packages into staging using `xbps-src -r <repository> pkg <package>`.

## Publishing

The Git repository is the canonical published repository.

The existing Edge repository remains under `x86_64-musl/`.
Enterprise repositories will be published under
`enterprise/<baseline>/<repository>/`.

Publication sequence:

1. Build from authoritative package templates.
2. Validate metadata, architecture, dependencies, and compatibility.
3. Sign package archives locally.
4. Add approved packages and regenerate and sign the XBPS index.
5. Validate repository contents and signatures.
6. Commit and push repository changes to `main`.
7. GitHub Pages deploys the repository directories.

Private signing keys must never be committed or placed in GitHub Actions.

## Enterprise baseline manifests

Manifests are stored under `manifests/enterprise/<baseline>/`.

A baseline must not be marked released until its package set, dependency
closure, repository indexes, and installation/update behavior are validated.

Multiple supported baselines may coexist.

## Published package versions

The signed XBPS repository index is the source of truth for published
package versions.

Query it directly:

    xbps-query -Rs '<package-name>'
    xbps-query -R -p pkgver '<package-name>'

Do not infer published versions from source tags, local build directories,
or README history.

No separate repository version numbers or unnecessary release tags are used.
