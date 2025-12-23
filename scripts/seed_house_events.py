#!/usr/bin/env python3
from memory.continuum_v0_1 import append_v0_1_event, utc_ts, _default_path

print("[seed] Appending initial continuum anchors")

append_v0_1_event(
    event="naura.snapshot",
    session_id="boot",
    corr_id="boot-naura",
    data={
        "mode": "observe",
        "depth": "N",
        "risk_flags": [],
        "actions": [],
    },
    meta={"phase": "Integration", "ts": utc_ts()},
)

append_v0_1_event(
    event="policy.anti_idol",
    session_id="boot",
    corr_id="boot-policy",
    data={
        "anti_idol_trigger": False,
        "anti_idol_reasons": [],
        "tone_applied": False,
    },
    meta={"phase": "Integration", "ts": utc_ts()},
)

append_v0_1_event(
    event="continuum.anchor.created",
    session_id="boot",
    corr_id="boot-anchor",
    data={
        "phase": "Integration",
        "manifest_path": "",
        "meta_anchor_path": "",
        "anchor_hash": "",
    },
    meta={"phase": "Integration", "ts": utc_ts()},
)

print("[seed] done.")

