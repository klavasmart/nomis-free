#!/usr/bin/env python3
"""
House self-test: verifies that Nomis House organs are coherent and continuum is loaded.
"""
import requests
import sys
import json
from datetime import datetime, timezone

API_URL = "http://127.0.0.1:8081/api/nomis/house"

def main():
    try:
        resp = requests.get(API_URL, timeout=10)
        data = resp.json()
    except Exception as e:
        print(f"[selftest] ❌ API not reachable: {e}")
        sys.exit(1)

    if data.get("status") != "ok":
        print(f"[selftest] ❌ House status not ok: {data}")
        sys.exit(2)

    organs = data.get("organs", {})
    bad = [k for k, v in organs.items() if v != "ok"]
    if bad:
        print(f"[selftest] ⚠️ Some organs degraded: {bad}")
        sys.exit(3)

    phase = data.get("phase")
    if phase != "Integration":
        print(f"[selftest] ⚠️ Unexpected phase: {phase}")
        sys.exit(4)

    ts = data.get("last_updated_ts")
    if ts:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        age_s = (datetime.now(timezone.utc) - dt).total_seconds()
        if age_s > 3600:
            print(f"[selftest] ⚠️ Snapshot stale ({age_s:.0f}s old)")
        else:
            print(f"[selftest] ✅ House Ready — phase={phase}, updated {ts}")
    else:
        print(f"[selftest] ⚠️ No last_updated_ts in response")

if __name__ == "__main__":
    main()
