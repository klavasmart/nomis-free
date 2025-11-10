#!/usr/bin/env bash
set -euo pipefail

TARGET_DIR="vendor/ark-codex"
echo "[Ark] installing into: $TARGET_DIR"
mkdir -p "$TARGET_DIR" "$TARGET_DIR"/{ark,engines,hooks,prompts,scripts,tools}

# README.md
cat > "$TARGET_DIR/README.md" <<'EOR'
# Ark Codex (MVP)

Локальный кодекс/агент, который:
1) генерирует **полный unified git diff**;
2) проверяет патч (git apply --check) и применяет его;
3) прогоняет **R-quality-gate** (styler → lintr → testthat);
4) при успехе коммитит.

### Требования
- Python 3.10+
- R 4.2+ с пакетами: `styler`, `lintr`, `testthat`
- Ollama (локально), модель: `deepseek-coder:1.3b-instruct-q4_K_M`

### Быстрый старт
cd vendor/ark-codex
make hooks
ROOT=. ./scripts/ark.sh plan "Проверочный dry-run"
EOR

# codex.yml
cat > "$TARGET_DIR/codex.yml" <<'EOR'
model:
  provider: ollama
  name: deepseek-coder:1.3b-instruct-q4_K_M
  endpoint: http://127.0.0.1:11434/api/generate
  max_tokens: 2048
  temperature: 0.2

policies:
  require_unified_diff: true
  allow_file_globs:
    - "**/*.R"
    - "**/*.Rmd"
    - "**/*.py"
  deny_paths:
    - ".git/**"
    - "**/.Rproj.user/**"

quality_gate:
  steps:
    - name: styler
      cmd: ["Rscript", "tools/quality_gate.R", "styler"]
    - name: lintr
      cmd: ["Rscript", "tools/quality_gate.R", "lintr"]
    - name: testthat
      cmd: ["Rscript", "tools/quality_gate.R", "testthat"]
  fail_on:
    - "styler"
    - "lintr"

git:
  sign_commits: false
  author: "Ark Codex <ark@example.local>"
EOR

# prompts/system_prompt.txt
cat > "$TARGET_DIR/prompts/system_prompt.txt" <<'EOR'
Ты — Ark, локальный инженер-кодекс. Верни ТОЛЬКО единый patch формата unified git diff.

Требования к ответу:
- Никакого текста вне diff.
- Обязательные заголовки:
  diff --git a/<path> b/<path>
  index <hash>..<hash> <mode>
  --- a/<path>
  +++ b/<path>
  @@ -old,+new @@
- Новый файл: используй /dev/null и new file mode.
- Соблюдай tidyverse-стиль для R (snake_case, пробелы, |>), не используй T/F вместо TRUE/FALSE.
- Меняй только файлы из задачи; не трогай двоичные и lock-файлы.
- Если правка требует тестов — добавь минимальные testthat.
EOR

# engines/deepseek_engine.py
cat > "$TARGET_DIR/engines/deepseek_engine.py" <<'EOR'
from __future__ import annotations
import json
import urllib.request

class DeepseekEngine:
    """Простая обёртка над Ollama /api/generate."""
    def __init__(self, endpoint: str, model: str, max_tokens: int = 2048, temperature: float = 0.2):
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature

    def ask(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "options": {"temperature": self.temperature, "num_predict": self.max_tokens},
            "stream": False,
        }
        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:  # nosec B310
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("response", "")
EOR

# ark/utils.py
cat > "$TARGET_DIR/ark/utils.py" <<'EOR'
from __future__ import annotations
import os, re, subprocess
from pathlib import Path
from typing import Tuple

DIFF_HEADER_RE = re.compile(r"^diff --git a/.+ b/.+", re.MULTILINE)

def run(cmd: list[str], cwd: str | None = None, check: bool = True) -> Tuple[int, str, str]:
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = proc.communicate()
    if check and proc.returncode != 0:
        raise RuntimeError(f"Command failed {cmd}:\nSTDOUT:\n{out}\nSTDERR:\n{err}")
    return proc.returncode, out, err

def ensure_git_repo(root: Path) -> None:
    if not (root / ".git").exists():
        run(["git", "init"], cwd=str(root))

def validate_unified_diff(patch: str) -> None:
    if not DIFF_HEADER_RE.search(patch):
        raise ValueError("Ответ не похож на unified git diff (нет 'diff --git a/... b/...').")

def git_apply_check(patch: str, root: Path) -> None:
    proc = subprocess.Popen(["git", "apply", "--check", "-"], cwd=str(root), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = proc.communicate(input=patch)
    if proc.returncode != 0:
        raise RuntimeError(f"git apply --check не прошёл:\n{err}\n---\n{out}")

def git_apply(patch: str, root: Path) -> None:
    proc = subprocess.Popen(["git", "apply", "-"], cwd=str(root), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = proc.communicate(input=patch)
    if proc.returncode != 0:
        raise RuntimeError(f"git apply не прошёл:\n{err}\n---\n{out}")

def run_quality_gate(root: Path) -> None:
    for cmd in (["Rscript", "tools/quality_gate.R", "styler"],
                ["Rscript", "tools/quality_gate.R", "lintr"],
                ["Rscript", "tools/quality_gate.R", "testthat"]):
        code, out, err = run(cmd, cwd=str(root), check=False)
        print(out)
        if code != 0:
            raise RuntimeError(f"Quality gate failed: {' '.join(cmd)}\n{out}\n{err}")

def git_commit(root: Path, message: str, author: str | None = None) -> None:
    env = os.environ.copy()
    if author:
        name = author.split(" <")[0]
        email = author.split("<")[-1].rstrip(">")
        env.update({
            "GIT_AUTHOR_NAME": name,
            "GIT_COMMITTER_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_EMAIL": email,
        })
    run(["git", "add", "-A"], cwd=str(root))
    run(["git", "commit", "-m", message], cwd=str(root))
EOR

# ark/orchestrator.py
cat > "$TARGET_DIR/ark/orchestrator.py" <<'EOR'
from __future__ import annotations
import argparse, textwrap, yaml
from pathlib import Path

from engines.deepseek_engine import DeepseekEngine
from ark.utils import (
    ensure_git_repo, validate_unified_diff, git_apply_check,
    git_apply, run_quality_gate, git_commit,
)

def load_config(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)

def build_prompt(system_prompt_path: Path, task: str, repo_root: Path) -> str:
    system = system_prompt_path.read_text(encoding="utf-8")
    context = textwrap.dedent(f"""
        Репозиторий: {repo_root}
        Задача: {task}
        ВАЖНО: Выдай ТОЛЬКО валидный unified git diff.
    """)
    return system + "\n\n" + context

def main() -> None:
    p = argparse.ArgumentParser(description="Ark Codex Orchestrator")
    p.add_argument("mode", choices=["plan", "run"])
    p.add_argument("task")
    p.add_argument("--root", default=".")
    args = p.parse_args()

    repo_root = Path(args.root).resolve()
    ensure_git_repo(repo_root)

    cfg = load_config(Path("codex.yml"))
    engine = DeepseekEngine(
        endpoint=cfg["model"]["endpoint"],
        model=cfg["model"]["name"],
        max_tokens=cfg["model"].get("max_tokens", 2048),
        temperature=cfg["model"].get("temperature", 0.2),
    )

    prompt = build_prompt(Path("prompts/system_prompt.txt"), args.task, repo_root)
    patch = engine.ask(prompt)

    validate_unified_diff(patch)

    if args.mode == "plan":
        print(patch)
        return

    git_apply_check(patch, repo_root)
    git_apply(patch, repo_root)
    run_quality_gate(repo_root)

    author = cfg.get("git", {}).get("author")
    git_commit(repo_root, message=f"Ark: {args.task}", author=author)

if __name__ == "__main__":
    main()
EOR

# tools/quality_gate.R
cat > "$TARGET_DIR/tools/quality_gate.R" <<'EOR'
#!/usr/bin/env Rscript
args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 1) { stop("usage: quality_gate.R [styler|lintr|testthat]") }
mode <- args[[1]]

suppressPackageStartupMessages({
  library(styler); library(lintr); library(testthat)
})

root <- normalizePath(".")

run_styler <- function() {
  message("[styler] formatting...")
  styler::style_dir(path = root, filetype = c(".R", ".Rmd"))
}
run_lintr <- function() {
  message("[lintr] linting...")
  lints <- lintr::lint_package(path = root)
  print(lints)
  if (length(lints) > 0) stop(sprintf("lintr found %d issues", length(lints)))
}
run_testthat <- function() {
  if (!dir.exists(file.path(root, "tests"))) {
    message("[testthat] no tests/ directory, skipping"); return(invisible(TRUE))
  }
  message("[testthat] running tests...")
  testthat::test_dir(file.path(root, "tests"), reporter = "summary")
}

if (mode == "styler") run_styler() else if (mode == "lintr") run_lintr() else if (mode == "testthat") run_testthat() else stop("unknown mode")
EOR
chmod +x "$TARGET_DIR/tools/quality_gate.R"

# tools/r_helpers.R
cat > "$TARGET_DIR/tools/r_helpers.R" <<'EOR'
# Дополнительные правила стиля/линтеры будут тут.
EOR

# scripts/ark.sh
cat > "$TARGET_DIR/scripts/ark.sh" <<'EOR'
#!/usr/bin/env bash
set -euo pipefail
MODE=${1:-}; TASK=${2:-}
if [[ -z "$MODE" || -z "$TASK" ]]; then
  echo "usage: ark.sh [plan|run] 'task description'" >&2; exit 1
fi
ROOT=${ROOT:-.}
CDIR=$(cd "$(dirname "$0")/.." && pwd)
cd "$CDIR"
python3 -m ark.orchestrator "$MODE" "$TASK" --root "$ROOT"
EOR
chmod +x "$TARGET_DIR/scripts/ark.sh"

# scripts/index_builder.py
cat > "$TARGET_DIR/scripts/index_builder.py" <<'EOR'
from __future__ import annotations
def main() -> None:
    print("index builder: not implemented in MVP")
if __name__ == "__main__":
    main()
EOR

# hooks
cat > "$TARGET_DIR/hooks/pre-commit" <<'EOR'
#!/usr/bin/env bash
Rscript tools/quality_gate.R styler || exit 1
Rscript tools/quality_gate.R lintr  || exit 1
EOR
chmod +x "$TARGET_DIR/hooks/pre-commit"

cat > "$TARGET_DIR/hooks/prepare-commit-msg" <<'EOR'
#!/usr/bin/env bash
MSG_FILE=$1
echo "[Ark] $(date -u +%F) - $(head -n1 "$MSG_FILE")" > "$MSG_FILE"
EOR
chmod +x "$TARGET_DIR/hooks/prepare-commit-msg"

# Makefile (важны табы)
cat > "$TARGET_DIR/Makefile" <<'EOR'
.PHONY: plan run hooks
plan:
	./scripts/ark.sh plan "$(task)"
run:
	./scripts/ark.sh run "$(task)"
hooks:
	chmod +x hooks/*
	git config core.hooksPath hooks
EOR

echo "[Ark] done. Files installed at $TARGET_DIR"
