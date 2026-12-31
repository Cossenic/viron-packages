#!/usr/bin/env python3

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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


def promote(source, destination):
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

        promote(source, destination)

    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"PROMOTION FAILED: {error}")


if __name__ == "__main__":
    main()
