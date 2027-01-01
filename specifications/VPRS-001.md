# Viron Package & Release Specification (VPRS-001)

**Version:** 1.0 draft  
**Owner:** Cossenic Ltd  
**Status:** Draft for implementation review

## 1. Scope

This specification defines the shared identity, versioning, package metadata, publication and edition-policy contract used by Viron OS, SEBA Store, Viron System Manager (VSM), repository infrastructure and independent developers.

XBPS remains the package format, repository and package-operation engine. VPRS adds Viron-wide identity and distribution policy; it does not replace XBPS.

## 2. Permanent identities

### 2.1 Application ID
Every SEBA application receives a UUID assigned by SEBA. It is permanent and independent of display name, package name, publisher, version, edition and architecture. IDs are never reused. A fork receives a new UUID; SEBA may record its relationship to the upstream application.

### 2.2 Publisher ID
Every publisher receives a separate UUID. Publisher identity and verification are SEBA-controlled. Ownership transfers and maintainer delegation must be auditable.

### 2.3 Release ID
Each upstream application release receives a UUID. One release may have multiple edition- and architecture-specific package builds.

### 2.4 Package build identity
A package build is identified by application ID, release ID, package name, package version, edition ID and architecture. Distinct edition builds are distinct artifacts even when they contain the same upstream application version.

## 3. Edition identifiers

| Edition | ID | Policy |
|---|---:|---|
| Viron Edge | `01` | Rolling |
| Viron Enterprise | `02` | Curated and controlled |

Edition IDs are permanent identifiers, not release counters. New editions require explicit allocation.

## 4. Version convention

The adopted convention is:

`YY.MM.EDITION_ID.APPLICATION_VERSION_REVISION`

Example Edge version: `27.01.01.2.1_1`  
Example Enterprise version: `27.01.02.2.1_1`

- `YY`: release year.
- `MM`: release month.
- `EDITION_ID`: permanent edition identifier.
- `APPLICATION_VERSION`: encoded upstream application/component version.
- `REVISION`: XBPS package revision.

The application-version encoding must preserve upstream version meaning and produce a valid XBPS version. Prerelease and non-numeric upstream versions require a separately documented encoding rule before broad adoption. XBPS version ordering is not an authorization mechanism.

Legacy packages retain their existing versions. The four existing Edge exceptions are not to be renamed or rebuilt solely to fit the convention:
- `viron-appearance-policy-26.12.1_1.x86_64-musl.xbps`
- `viron-emerald-glass-icons-26.12.1_1.x86_64-musl.xbps`
- `viron-emerald-sddm-1.0_1.x86_64-musl.xbps`
- `viron-repository-bootstrap-1.0_1.x86_64-musl.xbps`

## 5. Package metadata

SEBA maintains structured application, publisher, release and package-build records. Developer-submitted fields must be separated from server-controlled fields.

Developer-supplied information includes application name, description, category, license, homepage, source location, upstream version, package name, architecture, dependencies and compatibility declarations.

SEBA-controlled information includes assigned UUIDs, publisher verification, submission state, review decisions, publication state, approval authority and audit timestamps.

Artifact hashes and signature-verification results must be calculated or verified by trusted infrastructure, not accepted as claims from a developer.

The JSON Schemas in `schemas/` define the initial interchange structures. Semantic validation remains necessary: JSON Schema cannot prove a signature, publisher identity, repository membership, valid XBPS version or authorization decision.

## 6. Publisher verification and trust

Publisher verification, application review, Enterprise approval and package-signature verification are independent controls.

A verified publisher is not automatically authorized to publish every application. An approved application does not make an unverified or incorrectly signed artifact trustworthy. SEBA must verify publisher status and submission authorization; repository tooling must verify package and repository signatures.

## 7. Publication and edition policy

### 7.1 Edge
An Edge submission passes SEBA validation and is explicitly accepted for Edge publication. Publication makes the approved build discoverable to Edge clients and available from the authorized Edge repository.

### 7.2 Enterprise
Enterprise availability always requires a separate review and explicit approval. Edge acceptance does not imply Enterprise approval. Approval is specific to the proposed Enterprise package build/release and destination baseline/repository; a later release requires its own review.

Enterprise E1 repositories:
- `enterprise/E1/base/x86_64-musl/`
- `enterprise/E1/security/x86_64-musl/`
- `enterprise/E1/apps/x86_64-musl/`

Enterprise repositories do not automatically synchronize from Edge. Enterprise publication requires an appropriate Enterprise build, repository placement, signed package and signed repository index.

### 7.3 Catalogue visibility
SEBA filters installable catalogue entries by the installed edition, architecture, compatibility and publication state. An Edge-only build must not be presented as installable on Enterprise. Catalogue visibility is not itself installation authorization.

## 8. Component responsibilities

| Component | Responsibility |
|---|---|
| Developer submission | Submit application and release information |
| SEBA | Identity registry, catalogue, publisher verification, review and edition eligibility |
| Repository infrastructure | Signed package and index publication |
| VSM | Installed package inventory, edition-aware update policy and user-facing system management |
| XBPS | Package installation, removal, dependency resolution and repository operations |
| Promotion tooling | Controlled publication of exact package artifacts |

VSM must determine the installed edition and use only its authorized repositories. It must not infer authorization from version ordering or catalogue presence. XBPS remains the execution engine.

## 9. Lifecycle and audit

Submission states: `submitted`, `validating`, `rejected`, `accepted`.

Publication states: `unpublished`, `published`, `withdrawn`, `deprecated`.

Enterprise review states: `not_requested`, `pending`, `approved`, `rejected`, `revoked`.

These states are controlled by SEBA or authorized services, never by developer-supplied values. SEBA records publisher verification, registration, review decisions, Enterprise approvals, publication, withdrawal, ownership changes and signing-identity changes. Withdrawal from one edition does not automatically withdraw another edition.

## 10. Security and compatibility

Private signing keys must never be committed to public repositories or exposed to CI. Package signatures and signed repository indexes remain authoritative for XBPS trust. Catalogue approval is not a substitute for signature verification.

Compatibility declarations must be explicit and machine-readable. Architecture and edition checks must occur before publication and installation. A package must not be promoted by renaming its archive or changing metadata without rebuilding and signing a legitimate artifact.

## 11. Implementation sequence

1. Validate the schemas and examples in this directory.
2. Define upstream-version encoding, dependency metadata and compatibility semantics.
3. Integrate metadata checks into local package promotion and CI.
4. Establish SEBA application/publisher identity and review records.
5. Implement edition-filtered catalogue APIs.
6. Integrate VSM inventory and update policy.
7. Test Edge/Enterprise isolation, upgrades, withdrawal and signing-key revocation.

## 12. Open items

This draft does not yet standardize the SEBA API, publisher identity proofing procedure, developer signing-key model, dependency representation, upstream prerelease-version encoding, compatibility semantics, Enterprise approval authority matrix, or revocation/incident response protocol. These must be resolved before claiming full conformance.

## 13. Conformance

A component conforms only to the requirements applicable to its role and only when it enforces both schema validation and the relevant semantic/security checks. No component may redefine application identity, edition IDs, version convention or publication eligibility independently.
