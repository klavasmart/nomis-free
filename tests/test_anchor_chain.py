import json
from pathlib import Path

import pytest

continuum_anchors = pytest.importorskip(
    "continuum.anchors",
    reason="continuum anchors helpers required",
)


def test_anchor_chain_hashes(tmp_base, engine):
    tail_hash = continuum_anchors.continuum_tail_hash(engine.nervous.tail(50))
    base_dir = Path(tmp_base) / "continuum"
    manifest_path = continuum_anchors.write_manifest(
        base_dir=base_dir,
        phase="Integration",
        text="manifest text",
    )
    anchor_path = continuum_anchors.write_meta_anchor(
        base_dir=base_dir,
        phase="Integration",
        manifest_path=manifest_path,
        prev_anchor_hash=None,
        continuum_tail_hash=tail_hash,
    )
    meta = json.loads(Path(anchor_path).read_text(encoding="utf-8"))
    assert meta["phase"] == "Integration"
    assert meta["manifest_hash"]
    assert meta["continuum_tail_hash"] == tail_hash
    assert meta["anchor_hash"]
