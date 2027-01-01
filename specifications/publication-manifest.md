# SEBA Publication Manifest Contract

**Status:** Implementation contract, VPRS-001
**Version:** 1.0

SEBA is the authority for application, publisher, release, package-build, review and publication decisions. Repository tooling consumes an immutable SEBA-issued authorization; it does not make or infer approval decisions.

## Artifact layout

For a package named `NAME-VERSION.x86_64-musl.xbps`, store:

- `NAME-VERSION.x86_64-musl.xbps.viron.json` — exact UTF-8 manifest bytes
- `NAME-VERSION.x86_64-musl.xbps.viron.json.sig` — detached Ed25519 signature over those exact bytes

The manifest is detached from XBPS metadata. The existing XBPS `.sig2` package signature and signed repository index remain independent and unchanged.

## Manifest fields

The JSON object has `schema_version = "1.0"` and these required fields:

- `authorization_id`, `application_id`, `publisher_id`, `release_id`, `package_build_id`: UUIDs assigned by SEBA.
- `package`: exact `filename`, `name`, `version`, `architecture`, `edition_id`, `sha256`.
- `destination`: one of `edge`, `enterprise/E1/base`, `enterprise/E1/security`, `enterprise/E1/apps`.
- `decision`: `published` and `authorized_at`; authorization is effective only when the detached signature verifies against a trusted SEBA public key.
- `publisher`: `verification_status` must be `verified`.
- `enterprise_approval`: required for edition `02`; contains approval ID, approved status, reviewer UUID, timestamp, exact package-build UUID and exact destination. It is forbidden for Edge.
- `signing`: `algorithm` is `Ed25519`, with a `key_id` identifying the trusted SEBA key.

The package SHA-256 is computed by trusted build/publication infrastructure over the exact XBPS archive. It is not accepted from developer-submitted metadata.

## Signature and trust

SEBA signs the exact manifest file bytes using Ed25519. No JSON reserialization or whitespace normalization is performed during verification. The detached signature is binary and is verified using OpenSSL:

```sh
openssl pkeyutl -verify -pubin -inkey seba-public.pem -rawin \
  -in package.viron.json -sigfile package.viron.json.sig
```

The public key is provisioned independently as a trusted repository/CI configuration input. The SEBA private key must remain in SEBA-controlled signing infrastructure and must never be committed to this repository or exposed to GitHub Actions. The key ID is checked against the trusted key configuration; a self-declared key ID is not trust.

The SEBA authorization signature and XBPS repository/package signatures serve different purposes. Neither replaces the other.

## Enforcement and migration

A VPRS-managed promotion must supply a manifest, detached signature and trusted SEBA public key. Promotion verifies the signature, manifest fields, destination, archive identity and archive SHA-256 before modifying the staged repository. The manifest and signature are copied alongside the archive. Existing legacy archives and packages without a manifest remain publishable during migration; absence of a manifest does not grant VPRS authorization to a package that is explicitly submitted as VPRS-managed.

CI independently repeats signature, schema, package hash, filename, edition and repository-placement checks for every manifest it finds. Enterprise requires an exact, approved Enterprise approval record. CI must not treat a JSON field as proof of approval without a valid SEBA signature.

Revocation is handled by SEBA issuing a new signed revocation/withdrawal decision and repository maintainers removing or quarantining the affected artifact. This initial contract does not define online key discovery or revocation transport; those remain SEBA integration work.
