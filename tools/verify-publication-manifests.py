#!/usr/bin/env python3
"""Verify SEBA-signed VPRS publication manifests in a repository checkout."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SCHEMA = Path(__file__).resolve().parents[1] / "specifications/schemas/publication-manifest.schema.json"
MANIFEST_SUFFIX = ".viron.json"
DESTINATIONS = {
    "edge": Path("x86_64-musl"),
    "enterprise/E1/base": Path("enterprise/E1/base/x86_64-musl"),
    "enterprise/E1/security": Path("enterprise/E1/security/x86_64-musl"),
    "enterprise/E1/apps": Path("enterprise/E1/apps/x86_64-musl"),
}


def fail(message):
    raise ValueError(message)


def verify_one(manifest_path, root, public_key, trusted_key_id, schema):
    raw = manifest_path.read_bytes()
    data = json.loads(raw)
    signature_path = Path(str(manifest_path) + ".sig")
    if not signature_path.is_file() or signature_path.stat().st_size == 0:
        fail(f"{manifest_path}: detached SEBA signature missing or empty")

    signing = data.get("signing", {})
    if signing.get("algorithm") != "Ed25519":
        fail(f"{manifest_path}: unsupported SEBA signing algorithm")
    if signing.get("key_id") != trusted_key_id:
        fail(f"{manifest_path}: untrusted SEBA key ID")

    subprocess.run([
        "openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(public_key),
        "-rawin", "-in", str(manifest_path), "-sigfile", str(signature_path),
    ], check=True)

    try:
        import jsonschema
    except ImportError:
        fail("Python package 'jsonschema' is required (install with: python3 -m pip install jsonschema)")
    jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker()).validate(data)

    package = data["package"]
    destination = data["destination"]
    expected_dir = DESTINATIONS[destination]
    if package["edition_id"] == "01" and destination != "edge":
        fail(f"{manifest_path}: Edge package targets non-Edge repository")
    if package["edition_id"] == "02" and not destination.startswith("enterprise/"):
        fail(f"{manifest_path}: Enterprise package targets non-Enterprise repository")

    approval = data.get("enterprise_approval")
    if package["edition_id"] == "02":
        if not approval:
            fail(f"{manifest_path}: Enterprise approval is required")
        if approval["package_build_id"] != data["package_build_id"]:
            fail(f"{manifest_path}: Enterprise approval is for a different package build")
        if approval["destination"] != destination:
            fail(f"{manifest_path}: Enterprise approval is for a different destination")
        if approval["status"] != "approved":
            fail(f"{manifest_path}: Enterprise approval is not approved")
    elif approval is not None:
        fail(f"{manifest_path}: Edge manifest must not contain Enterprise approval")

    if data["decision"]["status"] != "published":
        fail(f"{manifest_path}: SEBA publication decision is not published")
    if data["publisher"]["verification_status"] != "verified":
        fail(f"{manifest_path}: publisher is not verified")

    archive_name = str(manifest_path.name)[:-len(MANIFEST_SUFFIX)]
    if package["filename"] != archive_name:
        fail(f"{manifest_path}: manifest filename does not match archive")
    suffix = ".x86_64-musl.xbps"
    if not archive_name.endswith(suffix):
        fail(f"{manifest_path}: unexpected archive architecture or suffix")
    stem = archive_name[:-len(suffix)]
    match = re.fullmatch(r"(?P<name>.+)-(?P<version>\\d{2}\\..+)", stem)
    if not match:
        fail(f"{manifest_path}: cannot parse package name and version")
    version_pattern = re.compile(
        r"(?P<year>\\d{2})\\.(?P<month>0[1-9]|1[0-2])\\."
        r"(?P<edition>01|02)\\.(?P<application>\\d+(?:\\.\\d+)*)"
        r"_(?P<revision>[1-9]\\d*)"
    )
    version = version_pattern.fullmatch(match.group("version"))
    if not version:
        fail(f"{manifest_path}: invalid Viron package version")
    if match.group("name") != package["name"] or match.group("version") != package["version"]:
        fail(f"{manifest_path}: package name/version do not match archive filename")
    if version.group("edition") != package["edition_id"]:
        fail(f"{manifest_path}: package edition does not match its version")

    archive = root / expected_dir / archive_name
    if not archive.is_file():
        fail(f"{manifest_path}: package archive not found at {archive}")

    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != package["sha256"]:
        fail(f"{manifest_path}: package SHA-256 mismatch")

    print(f"Verified SEBA authorization and artifact: {archive}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument("--key-id", required=True, help="Expected trusted SEBA key ID")
    args = parser.parse_args()

    root = args.repo_root.resolve()
    public_key = args.public_key.resolve()
    if not public_key.is_file():
        parser.error(f"SEBA public key not found: {public_key}")

    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    manifests = sorted(root.rglob(f"*{MANIFEST_SUFFIX}"))
    if not manifests:
        print("No SEBA publication manifests present; legacy repository remains unchanged.")
        return

    for manifest in manifests:
        verify_one(manifest, root, public_key, args.key_id, schema)
    print(f"Verified {len(manifests)} SEBA publication manifest(s).")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, json.JSONDecodeError, subprocess.CalledProcessError) as error:
        sys.exit(f"SEBA MANIFEST VALIDATION FAILED: {error}")
