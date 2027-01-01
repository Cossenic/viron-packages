#!/usr/bin/env python3

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import jsonschema
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLICATION_SCHEMA = ROOT / "specifications/schemas/publication-manifest.schema.json"
KEY = Path.home() / ".config/viron/xbps/repository-private.pem"
SIGNER = "Cossenic Ltd - Viron OS"
ARCH = "x86_64-musl"

EDITIONS = {
    "edge": "01",
    "e1-base": "02",
    "e1-security": "02",
    "e1-apps": "02",
}

DESTINATIONS = {
    "edge": ROOT / ARCH,
    "e1-base": ROOT / "enterprise/E1/base" / ARCH,
    "e1-security": ROOT / "enterprise/E1/security" / ARCH,
    "e1-apps": ROOT / "enterprise/E1/apps" / ARCH,
}

VERSION_PATTERN = re.compile(
    r"(?P<year>\d{2})\."
    r"(?P<month>0[1-9]|1[0-2])\."
    r"(?P<edition>01|02)\."
    r"(?P<application>\d+(?:\.\d+)*)"
    r"_(?P<revision>[1-9]\d*)"
)


def run(command):
    print("+", " ".join(str(x) for x in command), flush=True)
    subprocess.run(command, check=True)


def output(command):
    return subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def parse_package_filename(filename):
    suffix = f".{ARCH}.xbps"

    if not filename.endswith(suffix):
        raise ValueError(f"Package must target {ARCH}: {filename}")

    stem = filename[:-len(suffix)]
    match = re.fullmatch(r"(?P<name>.+)-(?P<version>\d{2}\..+)", stem)

    if not match:
        raise ValueError("Package filename does not contain a Viron version.")

    package_name = match.group("name")
    package_version = match.group("version")
    version_match = VERSION_PATTERN.fullmatch(package_version)

    if not version_match:
        raise ValueError(
            f"Invalid Viron package version: {package_version}\n"
            "Expected: YY.MM.EDITION_ID.APPLICATION_VERSION_REVISION"
        )

    return package_name, package_version, version_match.groupdict()


def verify_package(source, package_name, package_version):
    pkgver = output(["xbps-uhelper", "binpkgver", str(source)])
    arch = output(["xbps-uhelper", "binpkgarch", str(source)])

    expected = f"{package_name}-{package_version}"

    if pkgver != expected:
        raise RuntimeError(
            f"Package version mismatch: expected {expected}, found {pkgver}"
        )

    if arch != ARCH:
        raise RuntimeError(
            f"Package architecture mismatch: expected {ARCH}, found {arch}"
        )


def validate_publication(source, target, manifest_path, signature_path, public_key, key_id, package_name, package_version):
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise RuntimeError(f"SEBA publication manifest is missing or unsafe: {manifest_path}")
    if not signature_path.is_file() or signature_path.is_symlink() or signature_path.stat().st_size == 0:
        raise RuntimeError("SEBA detached signature is missing, empty or unsafe.")
    if not public_key.is_file() or public_key.is_symlink():
        raise RuntimeError(f"Trusted SEBA public key is missing or unsafe: {public_key}")

    raw = manifest_path.read_bytes()
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"SEBA publication manifest is not valid UTF-8 JSON: {error}") from error

    schema = json.loads(PUBLICATION_SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    ).validate(data)
    signing = data.get("signing", {})
    if signing.get("algorithm") != "Ed25519" or signing.get("key_id") != key_id:
        raise RuntimeError("SEBA signing algorithm or trusted key ID mismatch.")

    run([
        "openssl", "pkeyutl", "-verify", "-pubin", "-inkey", str(public_key),
        "-rawin", "-in", str(manifest_path), "-sigfile", str(signature_path),
    ])

    package = data.get("package", {})
    destination_name = {
        "edge": "edge",
        "e1-base": "enterprise/E1/base",
        "e1-security": "enterprise/E1/security",
        "e1-apps": "enterprise/E1/apps",
    }[target]
    expected = {
        "filename": source.name,
        "name": package_name,
        "version": package_version,
        "architecture": ARCH,
        "edition_id": EDITIONS[target],
    }
    for field, value in expected.items():
        if package.get(field) != value:
            raise RuntimeError(f"SEBA manifest {field} mismatch: expected {value!r}, got {package.get(field)!r}.")
    if data.get("destination") != destination_name:
        raise RuntimeError("SEBA manifest destination does not match promotion target.")
    if data.get("decision", {}).get("status") != "published":
        raise RuntimeError("SEBA has not authorized publication.")
    if data.get("publisher", {}).get("verification_status") != "verified":
        raise RuntimeError("SEBA publisher is not verified.")

    if EDITIONS[target] == "02":
        approval = data.get("enterprise_approval")
        if not approval or approval.get("status") != "approved":
            raise RuntimeError("A signed, approved Enterprise review is required.")
        if approval.get("package_build_id") != data.get("package_build_id"):
            raise RuntimeError("Enterprise approval references a different package build.")
        if approval.get("destination") != destination_name:
            raise RuntimeError("Enterprise approval references a different destination.")
    elif "enterprise_approval" in data:
        raise RuntimeError("Edge publication must not contain Enterprise approval.")

    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    digest = digest.hexdigest()
    if package.get("sha256") != digest:
        raise RuntimeError("Package SHA-256 does not match SEBA publication manifest.")
    return manifest_path, signature_path


def promote(source, destination, publication=None):
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists() and not destination.is_dir():
        raise RuntimeError(f"Repository destination is not a directory: {destination}")

    backup = destination.parent / f".{destination.name}.backup-{os.getpid()}"

    if backup.exists():
        raise RuntimeError(f"Recovery backup already exists: {backup}")

    with tempfile.TemporaryDirectory(
        prefix=f".{destination.name}.promotion-",
        dir=destination.parent,
    ) as temporary:
        staged = Path(temporary) / "repository"

        if destination.exists():
            shutil.copytree(destination, staged, symlinks=True)
        else:
            staged.mkdir()

        target = staged / source.name

        if target.exists() or Path(str(target) + ".sig2").exists():
            raise RuntimeError(
                f"Refusing to overwrite an existing package: {source.name}"
            )

        shutil.copy2(source, target)

        if publication:
            manifest, manifest_signature = publication
            shutil.copy2(manifest, Path(str(target) + ".viron.json"))
            shutil.copy2(manifest_signature, Path(str(target) + ".viron.json.sig"))

        run([
            "xbps-rindex",
            "--privkey", str(KEY),
            "--signedby", SIGNER,
            "--sign-pkg", str(target),
        ])

        signature = Path(str(target) + ".sig2")
        if not signature.is_file() or signature.stat().st_size == 0:
            raise RuntimeError("Package signature is missing or empty.")

        run(["xbps-rindex", "--add", str(target)])

        run([
            "xbps-rindex",
            "--privkey", str(KEY),
            "--signedby", SIGNER,
            "--sign", str(staged),
        ])

        repodata = staged / f"{ARCH}-repodata"
        if not repodata.is_file() or repodata.stat().st_size == 0:
            raise RuntimeError("Repository metadata is missing or empty.")

        try:
            if destination.exists():
                os.rename(destination, backup)

            os.rename(staged, destination)
        except OSError as promotion_error:
            if backup.exists() and not destination.exists():
                try:
                    os.rename(backup, destination)
                except OSError as recovery_error:
                    raise RuntimeError(
                        f"Promotion failed: {promotion_error}. "
                        f"Recovery failed: {recovery_error}. "
                        f"Original repository preserved at: {backup}"
                    ) from promotion_error
            raise

        if backup.exists():
            try:
                shutil.rmtree(backup)
            except OSError as cleanup_error:
                print(
                    f"WARNING: promotion succeeded, but backup remains at "
                    f"{backup}: {cleanup_error}",
                    file=sys.stderr,
                )

        print("\nPromotion completed successfully.")
        print(f"Repository: {destination}")
        print(f"Package:    {destination / source.name}")
        print(f"Signature:  {destination / (source.name + '.sig2')}")
        print(f"Index:      {destination / (ARCH + '-repodata')}")

def main():
    parser = argparse.ArgumentParser(
        description="Safely promote one package into a signed Viron repository."
    )
    parser.add_argument("--target", required=True, choices=DESTINATIONS)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--manifest", type=Path, help="SEBA-issued publication manifest")
    parser.add_argument("--manifest-signature", type=Path, help="Detached Ed25519 signature")
    parser.add_argument("--seba-public-key", type=Path, help="Trusted SEBA Ed25519 public key")
    parser.add_argument("--seba-key-id", help="Expected trusted SEBA key ID")
    args = parser.parse_args()

    source_argument = args.package.expanduser()

    if source_argument.is_symlink():
        sys.exit("Symbolic-link package inputs are not accepted.")

    if not source_argument.is_file():
        sys.exit(f"Package archive does not exist: {source_argument}")

    source = source_argument.resolve()

    try:
        package_name, package_version, fields = parse_package_filename(source.name)

        expected_edition = EDITIONS[args.target]
        if fields["edition"] != expected_edition:
            raise ValueError(
                f"Target '{args.target}' requires edition {expected_edition}; "
                f"package uses edition {fields['edition']}."
            )

        verify_package(source, package_name, package_version)

        publication_args = (
            args.manifest, args.manifest_signature, args.seba_public_key, args.seba_key_id
        )
        if any(publication_args) and not all(publication_args):
            raise ValueError("Manifest, detached signature, public key and key ID must be supplied together.")

        publication = None
        if all(publication_args):
            manifest = args.manifest.expanduser().resolve()
            manifest_signature = args.manifest_signature.expanduser().resolve()
            public_key = args.seba_public_key.expanduser().resolve()
            publication = validate_publication(
                source, args.target, manifest, manifest_signature, public_key, args.seba_key_id,
                package_name, package_version
            )
        else:
            print("Legacy promotion mode: no SEBA authorization manifest supplied.")

        if not KEY.is_file():
            raise RuntimeError(f"Signing private key not found: {KEY}")

        destination = DESTINATIONS[args.target]
        if source.parent == destination.resolve():
            raise RuntimeError("Source package is already inside the target repository.")

        print(f"Package:      {package_name}")
        print(f"Version:      {package_version}")
        print(f"Edition:      {fields['edition']}")
        print(f"Architecture: {ARCH}")
        print(f"Source:       {source}")
        print(f"Destination:  {destination}")
        print(f"Signer:       {SIGNER}")
        print("\nThe repository will only be replaced after staging succeeds.")

        if input("\nType PROMOTE to continue: ") != "PROMOTE":
            sys.exit("Promotion cancelled.")

        promote(source, destination, publication)

    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError, jsonschema.ValidationError) as error:
        sys.exit(f"PROMOTION FAILED: {error}")


if __name__ == "__main__":
    main()
