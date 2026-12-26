# Viron Packages

Official signed XBPS binary package repository for Viron OS.

## Current package versions

The signed XBPS repository index is the single source of truth for published package versions. Query it directly:

```sh
xbps-query -Rs '<package-name>'
xbps-query -R -p pkgver '<package-name>'
```

For example:

```sh
xbps-query -R -p pkgver viron-emerald-glass-icons
```

This reports the exact version currently available to users from the configured Viron repository. Do not infer the current version from source tags, GitHub releases, local build directories, or README history.

## Repository

- Repository: `https://cossenic.github.io/viron-packages`
- Architecture: `x86_64-musl`
- Package format: XBPS
- Package manager: XBPS
- Git branch: `main` only

## Publishing

The Git repository is the canonical published repository. The signed package files and signed XBPS repository index are committed directly under `x86_64-musl/`. GitHub Pages deploys the contents of that directory from updates to `main`.

To publish an updated package:

1. Build the package using the Viron Void package templates.
2. Sign the package with the Viron repository signing key.
3. Add the package to the repository and regenerate/sign the repository index with `xbps-rindex`.
4. Commit and push the updated `x86_64-musl/` repository contents to `main`.

Preserve all existing packages and signatures when updating the index. Never commit private signing keys or credentials.

## Versioning policy

Each application has one authoritative XBPS package version, in the package metadata and signed repository index. Upgrade that version only when the application package itself is upgraded.

No separate repository version numbers, release tags, or release archives are used. The repository index always identifies the current package versions available to users.
