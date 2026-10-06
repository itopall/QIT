"""Stage 4 DEV Profiler — DEV/EVAL Firewall & Instance Loader.

Enforces:
1. Manifest digest verification before any instance is accessed.
2. Strict DEV-only filtering: Attempts to load or inspect EVAL instances raise PermissionError.
3. Immutable return of validated DEV instance dictionaries.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

FROZEN_MANIFEST_SHA256 = "3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f"
DEFAULT_CATALOG_PATH = Path("sources/QIT_M2_INSTANCES.json")

DEV_SLOT_IDS = (
    "SLOT-DEV-N3-MED-01",
    "SLOT-DEV-N3-MED-02",
    "SLOT-DEV-N4-HIGH-01",
    "SLOT-DEV-N4-MED-01",
)


def canonical_json_bytes(obj: Any) -> bytes:
    """Encode object to deterministic canonical wire bytes."""
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


def verify_manifest_digest(catalog_path: Path = DEFAULT_CATALOG_PATH) -> str:
    """Verify that catalog manifest matches the frozen digest exactly."""
    with open(catalog_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)

    computed = hashlib.sha256(canonical_json_bytes(catalog)).hexdigest()
    if computed != FROZEN_MANIFEST_SHA256:
        raise ValueError(
            f"Catalog manifest digest mismatch: computed {computed}, expected {FROZEN_MANIFEST_SHA256}"
        )
    return computed


def load_dev_instances_firewalled(
    catalog_path: Path = DEFAULT_CATALOG_PATH,
) -> Dict[str, Dict[str, Any]]:
    """Load ONLY DEV instances from catalog.

    Verifies manifest digest and strictly filters out EVAL instances.
    """
    verify_manifest_digest(catalog_path)

    with open(catalog_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)

    raw_instances = catalog["instances"]
    dev_instances: Dict[str, Dict[str, Any]] = {}

    for sid, inst in raw_instances.items():
        if inst.get("set_classification") == "DEV":
            if sid not in DEV_SLOT_IDS:
                raise ValueError(f"Unexpected DEV slot ID: {sid}")
            dev_instances[sid] = inst

    if len(dev_instances) != 4:
        raise ValueError(f"Expected exactly 4 DEV instances, found {len(dev_instances)}")

    return dev_instances


def load_single_dev_instance(
    slot_id: str,
    catalog_path: Path = DEFAULT_CATALOG_PATH,
) -> Dict[str, Any]:
    """Load a specific DEV instance.

    Raises PermissionError if slot_id is an EVAL slot or not in DEV_SLOT_IDS.
    """
    if slot_id not in DEV_SLOT_IDS:
        raise PermissionError(
            f"Firewall violation: Attempted to access non-DEV slot '{slot_id}' in Stage 4 DEV profiling."
        )

    dev_instances = load_dev_instances_firewalled(catalog_path)
    return dev_instances[slot_id]
