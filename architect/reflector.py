from architect.memory_manager import MemoryManager
import json

def summarize_failures(limit=50):
    mm = MemoryManager()
    recs = mm.get_recent(limit)
    fails = [r for r in recs if r.get("tags") and "failed" in r.get("tags")]
    # naive summarization: count common reasons
    reasons = {}
    for f in fails:
        reason = (f.get("meta") or {}).get("reason") or "unknown"
        reasons[reason] = reasons.get(reason, 0) + 1
    return {"fail_count": len(fails), "by_reason": reasons}
