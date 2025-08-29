import time, os, ast
from pathlib import Path
from typing import Set, Dict, List

class SimpleWatcher:
    def __init__(self, root: str = ".", poll_interval: float = 2.0):
        self.root = Path(root)
        self.poll = poll_interval
        self._mtimes = {}

    def scan(self) -> List[Path]:
        changed = []
        for p in self.root.rglob("*.py"):
            try:
                m = p.stat().st_mtime
            except Exception:
                continue
            old = self._mtimes.get(str(p))
            if old is None:
                self._mtimes[str(p)] = m
                continue
            if m != old:
                self._mtimes[str(p)] = m
                changed.append(p)
        return changed

    def compute_imports(self, file: Path) -> Set[str]:
        res = set()
        try:
            src = file.read_text(encoding="utf-8")
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for n in node.names:
                        res.add(n.name.split(".")[0])
                if isinstance(node, ast.ImportFrom):
                    if node.module:
                        res.add(node.module.split(".")[0])
        except Exception:
            pass
        return res

    def loop(self, on_change):
        while True:
            changed = self.scan()
            for p in changed:
                deps = self.compute_imports(p)
                on_change(p, deps)
            time.sleep(self.poll)
