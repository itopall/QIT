"""Task 31D: Frozen Fixture Loader.

Loads and validates the 32 canonical scheduling fixtures frozen in Task 31B.
Strictly read-only; verifies SHA-256 digests against fixtures/task31b/sha256.json.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = ROOT / "fixtures/task31b"
SHA256_MANIFEST_PATH = FIXTURES_DIR / "sha256.json"
FIXTURE_MANIFEST_PATH = ROOT / "experiments/task31b/fixture_manifest.json"

AUTHORIZED_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 33))
GROUP_A_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(1, 17))
GROUP_B_FIXTURES: tuple[str, ...] = tuple(f"fixture_{i:02d}" for i in range(17, 33))


class FixtureIntegrityError(RuntimeError):
    """Raised when fixture files, hashes, or manifests fail integrity checks."""
    pass


def load_sha256_manifest() -> dict[str, Any]:
    """Load canonical SHA-256 manifest."""
    if not SHA256_MANIFEST_PATH.exists():
        raise FixtureIntegrityError(f"SHA-256 manifest missing: {SHA256_MANIFEST_PATH}")
    return json.loads(SHA256_MANIFEST_PATH.read_text(encoding="utf-8"))


def load_fixture_manifest() -> dict[str, Any]:
    """Load Task 31B fixture metadata manifest."""
    if not FIXTURE_MANIFEST_PATH.exists():
        raise FixtureIntegrityError(f"Fixture manifest missing: {FIXTURE_MANIFEST_PATH}")
    return json.loads(FIXTURE_MANIFEST_PATH.read_text(encoding="utf-8"))


def load_single_fixture(fixture_id: str, fixtures_dir: Path | None = None) -> dict[str, Any]:
    """Load a single canonical fixture, validating file and canonical SHA-256.

    Extracts:
    - problem: dict containing jobs, machines, calendars, processing times
    - threshold_T: int makespan threshold
    - metadata: dict containing slot, group, n_qubits, etc.
    """
    if fixture_id not in AUTHORIZED_FIXTURES:
        raise FixtureIntegrityError(f"Unauthorized fixture requested: {fixture_id}")

    base_dir = fixtures_dir or FIXTURES_DIR
    cpath = base_dir / fixture_id / "canonical.json"
    if not cpath.exists():
        raise FixtureIntegrityError(f"Fixture file missing for {fixture_id}: {cpath}")

    raw_bytes = cpath.read_bytes()
    raw_hash = hashlib.sha256(raw_bytes).hexdigest()

    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise FixtureIntegrityError(f"Corrupted JSON in {fixture_id}: {exc}") from exc

    if not isinstance(payload, dict):
        raise FixtureIntegrityError(f"Payload for {fixture_id} must be a dict")

    for req_key in ("problem", "threshold_T", "metadata"):
        if req_key not in payload:
            raise FixtureIntegrityError(f"Missing key '{req_key}' in {fixture_id}")

    canonical_bytes = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    canonical_hash = hashlib.sha256(canonical_bytes).hexdigest()

    # Verify against sha256.json
    manifest = load_sha256_manifest()
    if fixture_id not in manifest:
        raise FixtureIntegrityError(f"Fixture {fixture_id} not in sha256.json")

    expected_file_hash = manifest[fixture_id]["files"]["canonical.json"]
    expected_canonical_hash = manifest[fixture_id]["canonical_sha256"]

    if raw_hash != expected_file_hash:
        raise FixtureIntegrityError(
            f"File hash mismatch for {fixture_id}: expected {expected_file_hash}, got {raw_hash}"
        )
    if canonical_hash != expected_canonical_hash:
        raise FixtureIntegrityError(
            f"Canonical hash mismatch for {fixture_id}: expected {expected_canonical_hash}, got {canonical_hash}"
        )

    # Verify group membership consistency
    meta = payload["metadata"]
    slot = meta.get("slot")
    group = meta.get("group")
    if fixture_id in GROUP_A_FIXTURES:
        if group != "A" or slot not in range(1, 17):
            raise FixtureIntegrityError(f"Group A metadata mismatch in {fixture_id}: group={group}, slot={slot}")
    elif fixture_id in GROUP_B_FIXTURES:
        if group != "B" or slot not in range(17, 33):
            raise FixtureIntegrityError(f"Group B metadata mismatch in {fixture_id}: group={group}, slot={slot}")

    return {
        "fixture_id": fixture_id,
        "slot": slot,
        "group": group,
        "problem": payload["problem"],
        "threshold_T": payload["threshold_T"],
        "metadata": meta,
        "canonical_sha256": canonical_hash,
        "file_sha256": raw_hash,
    }


def load_all_fixtures(fixtures_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load all 32 authorized fixtures, enforcing completeness and uniqueness."""
    fixtures = {}
    seen_slots = set()

    for fix_id in AUTHORIZED_FIXTURES:
        loaded = load_single_fixture(fix_id, fixtures_dir=fixtures_dir)
        slot = loaded["slot"]
        if slot in seen_slots:
            raise FixtureIntegrityError(f"Duplicate slot encountered: {slot}")
        seen_slots.add(slot)
        fixtures[fix_id] = loaded

    if len(fixtures) != 32:
        raise FixtureIntegrityError(f"Expected 32 fixtures, loaded {len(fixtures)}")

    return fixtures
