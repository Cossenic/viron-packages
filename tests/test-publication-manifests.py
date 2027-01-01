#!/usr/bin/env python3
"""Integration tests for SEBA publication-manifest verification.

Uses temporary Ed25519 keys and synthetic package archives. No repository keys,
real packages, network access, or publication operations are involved.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "tools/verify-publication-manifests.py"
KEY_ID = "test-ed25519-key"
ARCHIVE = "viron-test-27.01.01.1.1_1.x86_64-musl.xbps"
DESTINATION = "edge"


def uid():
    return str(uuid.uuid4())


def run(command, *, success=True):
    result = subprocess.run(command, text=True, capture_output=True)
    if success and result.returncode != 0:
        raise AssertionError(
            f"Command failed: {' '.join(map(str, command))}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    if not success and result.returncode == 0:
        raise AssertionError(
            f"Command unexpectedly succeeded: {' '.join(map(str, command))}"
        )
    return result


def make_manifest(archive_bytes, *, edition="01", destination=DESTINATION, archive_name=ARCHIVE):
    package_build_id = uid()
    data = {
        "schema_version": "1.0",
        "authorization_id": uid(),
        "application_id": uid(),
        "publisher_id": uid(),
        "release_id": uid(),
        "package_build_id": package_build_id,
        "package": {
            "filename": archive_name,
            "name": "viron-test",
            "version": "27.01.01.1.1_1",
            "architecture": "x86_64-musl",
            "edition_id": edition,
            "sha256": hashlib.sha256(archive_bytes).hexdigest(),
        },
        "destination": destination,
        "decision": {
            "status": "published",
            "authorized_at": datetime.now(timezone.utc).isoformat(),
        },
        "publisher": {"verification_status": "verified"},
        "signing": {"algorithm": "Ed25519", "key_id": KEY_ID},
    }
    if edition == "02":
        data["enterprise_approval"] = {
            "approval_id": uid(),
            "status": "approved",
            "reviewer_id": uid(),
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "package_build_id": package_build_id,
            "destination": destination,
        }
    return data


class PublicationManifestTests:
    def __init__(self, temp):
        self.temp = Path(temp)
        self.repo = self.temp / "repo"
        self.repo.mkdir()
        self.private_key = self.temp / "seba-test-private.pem"
        self.public_key = self.temp / "seba-test-public.pem"
        run(["openssl", "genpkey", "-algorithm", "ED25519",
             "-out", str(self.private_key)])
        run(["openssl", "pkey", "-in", str(self.private_key),
             "-pubout", "-out", str(self.public_key)])

    def fixture(self, *, edition="01", destination="edge", archive_bytes=b"synthetic-xbps-payload"):
        directory = {
            "edge": "x86_64-musl",
            "enterprise/E1/base": "enterprise/E1/base/x86_64-musl",
            "enterprise/E1/security": "enterprise/E1/security/x86_64-musl",
            "enterprise/E1/apps": "enterprise/E1/apps/x86_64-musl",
        }[destination]
        target = self.repo / directory
        target.mkdir(parents=True, exist_ok=True)
        archive_name = ARCHIVE if edition == "01" else ARCHIVE.replace("27.01.01.", "27.01.02.")
        archive = target / archive_name
        archive.write_bytes(archive_bytes)
        manifest = target / (archive_name + ".viron.json")
        signature = Path(str(manifest) + ".sig")
        data = make_manifest(archive_bytes, edition=edition, destination=destination, archive_name=archive_name)
        raw = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        manifest.write_bytes(raw)
        run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey",
             str(self.private_key), "-in", str(manifest), "-out", str(signature)])
        return archive, manifest, signature, data

    def verify(self, success=True):
        return run([
            sys.executable, str(VERIFIER),
            "--repo-root", str(self.repo),
            "--public-key", str(self.public_key),
            "--key-id", KEY_ID,
        ], success=success)

    def test_valid_edge(self):
        self.fixture()
        self.verify()

    def test_tampered_archive_rejected(self):
        archive, _, _, _ = self.fixture()
        archive.write_bytes(b"tampered-payload")
        self.verify(success=False)

    def test_tampered_signature_rejected(self):
        _, _, signature, _ = self.fixture()
        signature.write_bytes(b"invalid-signature")
        self.verify(success=False)

    def test_wrong_trusted_key_id_rejected(self):
        self.fixture()
        result = run([
            sys.executable, str(VERIFIER),
            "--repo-root", str(self.repo),
            "--public-key", str(self.public_key),
            "--key-id", "different-key",
        ], success=False)
        assert "untrusted SEBA key ID" in result.stderr

    def test_edge_cannot_claim_enterprise_destination(self):
        self.fixture(destination="enterprise/E1/base")
        self.verify(success=False)

    def test_enterprise_requires_approval(self):
        self.fixture(edition="02", destination="enterprise/E1/base")
        manifest = next(self.repo.rglob("*.viron.json"))
        data = json.loads(manifest.read_text())
        data.pop("enterprise_approval")
        manifest.write_text(json.dumps(data, separators=(",", ":")))
        signature = Path(str(manifest) + ".sig")
        run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey",
             str(self.private_key), "-in", str(manifest), "-out", str(signature)])
        result = self.verify(success=False)

    def test_malformed_json_rejected(self):
        _, manifest, _, _ = self.fixture()
        manifest.write_text("{not-json")
        self.verify(success=False)

    def test_legacy_repository_without_manifests_passes(self):
        self.verify()


def main():
    import unittest

    with tempfile.TemporaryDirectory(prefix="viron-seba-tests-") as temp:
        suite = unittest.TestSuite()
        test_class = unittest.TestCase
        harness = PublicationManifestTests(temp)
        cases = [
            "test_valid_edge",
            "test_tampered_archive_rejected",
            "test_tampered_signature_rejected",
            "test_wrong_trusted_key_id_rejected",
            "test_edge_cannot_claim_enterprise_destination",
            "test_enterprise_requires_approval",
            "test_malformed_json_rejected",
            "test_legacy_repository_without_manifests_passes",
        ]
        for name in cases:
            def test(self, method=name):
                harness.repo = Path(temp) / ("repo-" + method)
                harness.repo.mkdir()
                getattr(harness, method)()
            suite.addTest(type("ManifestTest", (test_class,), {name: test})(name))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful():
            raise SystemExit(1)


if __name__ == "__main__":
    main()
