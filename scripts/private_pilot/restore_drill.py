"""Rehearse authenticated encrypted recovery with synthetic SQLite stores only."""

import argparse
from contextlib import closing
from dataclasses import asdict, dataclass
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from unittest.mock import patch

from editorial_dashboard import review, storage, website_settings
from private_library.contracts import (
    DiscoverySnapshot, Extraction, KnowledgeUnit, Observation, Page, Rights, SourceIdentity,
)
from private_library.sqlite_registry import SQLiteRegistry

STORE_NAMES = ("registry.sqlite3", "editorial.sqlite3")
FORMAT = "dbb-synthetic-recovery-v1"
PUBLIC_FIXTURE_PASSPHRASE = b"PUBLIC-SYNTHETIC-BACKUP-FIXTURE-v1\n"
MAX_STORE_BYTES = 1_000_000
MAX_ARCHIVE_BYTES = 2_100_000
MIME = "text/plain"
SCOPE = "synthetic-pilot-restore"


class PilotError(RuntimeError):
    """Fixed operational code with no contents, paths, or command output."""


@dataclass(frozen=True)
class Result:
    stores_restored: int
    integrity_checks: int
    cross_store_links_checked: int
    tamper_rejected: bool


def _exclusive(path, content):
    fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as target:
        target.write(content)


def _integrity(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise PilotError("sqlite_integrity_failed")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise PilotError("sqlite_foreign_key_check_failed")


def _snapshot(original, target):
    _exclusive(target, b"")
    with closing(sqlite3.connect(original.as_uri() + "?mode=ro", uri=True)) as source:
        with closing(sqlite3.connect(target)) as copy:
            source.backup(copy)
            _integrity(copy)


def _seed(root):
    identity = SourceIdentity("synthetic-pilot", "sample-source")
    rights = Rights("owned", "internal", True, "denied")
    fixture = KnowledgeUnit("unit", "Synthetic private pilot text.", Page(1))
    with SQLiteRegistry(root / STORE_NAMES[0], scope=SCOPE, supported_mime_types={MIME}) as registry:
        outcome, = registry.reconcile(DiscoverySnapshot(SCOPE, 1, True, (
            Observation(identity, "1", MIME),
        )))
        registry.set_rights(outcome.source_id, "1", rights)
        lease = registry.claim(outcome.source_id)
        registry.complete(lease, Extraction(identity, "1", "synthetic-v1", (fixture,)))
    with patch.multiple(storage, ROOT=root, DATABASE=root / STORE_NAMES[1]):
        storage.initialize()
        review.initialize_review()
        website_settings.initialize_settings()
        # The title is a synthetic cross-store marker, never a production coupling.
        draft = storage.create_draft(outcome.source_id, fixture.text)
        review.transition(draft["id"], 1, "submit")
        review.transition(draft["id"], 1, "approve")
        storage.save_draft(draft["title"], "Edited synthetic pilot text.", 1, draft["id"])
        current = website_settings.get_settings()
        website_settings.save_settings({**current["configuration"], "homepage_heading": "Synthetic"}, 1)
    return outcome.source_id, rights, fixture, draft["id"]


def _bundle(source, target, *, stores=STORE_NAMES, format_id=FORMAT):
    # Quiescence is required across both stores before copying the group.
    for name in stores:
        _snapshot(source / name, target / name)
    data = {name: (target / name).read_bytes() for name in stores}
    if any(len(blob) > MAX_STORE_BYTES for blob in data.values()):
        raise PilotError("synthetic_archive_limit")
    index = {name: sha256(blob).hexdigest() for name, blob in data.items()}
    data["manifest.json"] = json.dumps({"format": format_id, "sha256": index}, sort_keys=True).encode("ascii")
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as writer:
        for name, blob in data.items():
            item = tarfile.TarInfo(name)
            item.size = len(blob)
            item.mode = 0o600
            writer.addfile(item, io.BytesIO(blob))
    return archive.getvalue()


def _crypto_tools():
    # Use a controlled system executable search path and ignore user configuration.
    gpg = shutil.which("gpg", path=os.defpath)
    gpgconf = shutil.which("gpgconf", path=os.defpath)
    if not gpg or not gpgconf:
        raise PilotError("gpg_required")
    return gpg, gpgconf


def _crypto(gpg, home, source, target, *, decrypt=False):
    args = [gpg, "--no-options", "--homedir", str(home), "--batch", "--quiet",
            "--no-symkey-cache", "--pinentry-mode", "loopback", "--passphrase-fd", "0",
            "--output", str(target)]
    args += ["--decrypt"] if decrypt else [
        "--compress-algo", "none", "--cipher-algo", "AES256", "--s2k-mode", "3",
        "--s2k-digest-algo", "SHA256", "--symmetric",
    ]
    args += ["--", str(source)]
    # Output and stderr can contain private paths. Do not retain or relay them.
    result = subprocess.run(args, input=PUBLIC_FIXTURE_PASSPHRASE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=30, check=False,
                            env={"PATH": os.defpath, "HOME": str(home), "LC_ALL": "C"})
    if result.returncode != 0:
        raise PilotError("archive_cryptography_failed")


def _unpack(plaintext, destination, *, stores=STORE_NAMES, format_id=FORMAT):
    archive_limit = MAX_ARCHIVE_BYTES + (len(stores) - len(STORE_NAMES)) * MAX_STORE_BYTES
    if not 1 <= len(plaintext) <= archive_limit:
        raise PilotError("synthetic_archive_limit")
    expected = {*stores, "manifest.json"}
    data = {}
    with tarfile.open(fileobj=io.BytesIO(plaintext), mode="r:") as reader:
        for item in reader:
            if item.name not in expected or item.name in data or not item.isfile():
                raise PilotError("invalid_archive_members")
            limit = 512 if item.name == "manifest.json" else MAX_STORE_BYTES
            if not 1 <= item.size <= limit:
                raise PilotError("invalid_archive_size")
            with reader.extractfile(item) as stream:
                data[item.name] = stream.read(limit + 1)
    if data.keys() != expected:
        raise PilotError("missing_archive_member")
    manifest = json.loads(data["manifest.json"])
    if manifest != {"format": format_id, "sha256": {name: sha256(data[name]).hexdigest() for name in stores}}:
        raise PilotError("invalid_archive_hashes")
    for name in stores:
        _exclusive(destination / name, data[name])
        with closing(sqlite3.connect((destination / name).as_uri() + "?mode=ro", uri=True)) as db:
            _integrity(db)


def _verify(root, seed):
    source_id, rights, fixture, draft_id = seed
    with SQLiteRegistry(root / STORE_NAMES[0], scope=SCOPE, supported_mime_types={MIME}) as registry:
        unit, = registry.read_units(source_id, "1")
        if (registry.get_revision(source_id, "1").rights != rights
                or (unit.unit, unit.classification_status) != (fixture, "unclassified")):
            raise PilotError("restored_registry_mismatch")
    with patch.multiple(storage, ROOT=root, DATABASE=root / STORE_NAMES[1]):
        revisions = storage.get_revisions(draft_id)
        if ([item["revision"] for item in revisions] != [2, 1]
                or revisions[0]["title"] != source_id
                or review.get_review(draft_id)["state"] != "draft"
                or website_settings.get_settings()["revision"] != 2):
            raise PilotError("restored_editorial_mismatch")
        with storage.connect() as db:
            history = [row[0] for row in db.execute("SELECT state FROM editorial_reviews")]
            if history != ["approved"]:
                raise PilotError("restored_review_history_mismatch")


def rehearse(scratch=None):
    """Create, corrupt, and restore temporary synthetic data under the caller's umask."""
    return _rehearse_group(scratch, stores=STORE_NAMES, format_id=FORMAT, seed_group=_seed, verify_group=_verify)


def _rehearse_group(scratch, *, stores, format_id, seed_group, verify_group, after_snapshot=None):
    if scratch is not None:
        metadata = Path(scratch).lstat()
        if (not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.getuid()
                or stat.S_IMODE(metadata.st_mode) & 0o077):
            raise PilotError("private_scratch_required")
    gpg, gpgconf = _crypto_tools()
    with TemporaryDirectory(prefix="dbb-synthetic-recovery-", dir=scratch) as directory:
        root = Path(directory)
        source, staging, restored, home = (root / name for name in ("source", "staging", "restored", "gpg"))
        for folder in (source, staging, restored, home):
            folder.mkdir(mode=0o700)
        try:
            seed = seed_group(source)
            plaintext, encrypted, recovered, corrupted = (root / name for name in (
                "synthetic.tar", "synthetic.gpg", "restored.tar", "tampered.gpg",
            ))
            _exclusive(plaintext, _bundle(source, staging, stores=stores, format_id=format_id))
            if after_snapshot is not None:
                seed = after_snapshot(source, seed)
            _crypto(gpg, home, plaintext, encrypted)
            plaintext.unlink()
            payload = encrypted.read_bytes()
            modified = bytearray(payload)
            modified[-10] ^= 1
            _exclusive(corrupted, modified)
            try:
                _crypto(gpg, home, corrupted, root / "rejected.tar", decrypt=True)
            except PilotError as exc:
                if str(exc) != "archive_cryptography_failed":
                    raise
            else:
                raise PilotError("tampered_archive_accepted")
            _crypto(gpg, home, encrypted, recovered, decrypt=True)
            _unpack(recovered.read_bytes(), restored, stores=stores, format_id=format_id)
            verify_group(restored, seed)
        finally:
            subprocess.run([gpgconf, "--homedir", str(home), "--kill", "gpg-agent"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5, check=False,
                           env={"PATH": os.defpath, "HOME": str(home), "LC_ALL": "C"})
    return Result(len(stores), len(stores), 1, True)


def main():
    parser = argparse.ArgumentParser(description="Rehearse encrypted recovery of synthetic data only.")
    parser.add_argument("--scratch", type=Path, help="Existing private working directory")
    args = parser.parse_args()
    try:
        result = rehearse(args.scratch)
    except KeyboardInterrupt:
        parser.exit(130, "synthetic_recovery_interrupted\n")
    except (PilotError, OSError, ValueError, tarfile.TarError, sqlite3.Error, subprocess.SubprocessError):
        parser.exit(1, "synthetic_recovery_failed\n")
    print(json.dumps(asdict(result), sort_keys=True))


if __name__ == "__main__":
    main()
