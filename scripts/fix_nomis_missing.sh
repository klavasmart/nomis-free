#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-$HOME/nomis_project}"
cd "$PROJECT_DIR" || exit 1
echo "[*] Fixer: populating missing Nomis scaffolding in $PROJECT_DIR"

# 1) Fill memory short-term / macro if empty
SHORT="memory/short_term.json"
MACRO="memory/macro_summaries.json"
mkdir -p memory/continuum
[ -f "$SHORT" ] || echo "[]" > "$SHORT"
[ -f "$MACRO" ] || echo "[]" > "$MACRO"
echo "[+] memory files ensured: $SHORT, $MACRO"

# 2) Fast model runner stub
mkdir -p models/fast_model
cat > models/fast_model/run_fast_model.sh <<'SH2'
#!/usr/bin/env bash
# run_fast_model.sh - fast-path stub (DeepSeek-Coder placeholder)
PROMPT="$*"
if [ -z "$PROMPT" ]; then
  PROMPT="(пустой prompt)"
fi
# Simple lightweight echo-response — replace with actual fast model call later
echo "[FAST-STUB] Ответ (черновой) для: $PROMPT"
SH2
chmod +x models/fast_model/run_fast_model.sh
echo "[+] fast_model runner stub: models/fast_model/run_fast_model.sh"

# 3) lora scaffolding
mkdir -p lora/adapters
[ -f lora/train_lora.py ] || cat > lora/train_lora.py <<'PY'
#!/usr/bin/env python3
"""
lora/train_lora.py - skeleton for LoRA fine-tuning pipeline.
Fill in dataset paths, training hyperparameters and framework calls.
"""
def main():
    print("LoRA training stub. Implement training using PEFT / LoRA libraries here.")

if __name__ == "__main__":
    main()
PY
chmod +x lora/train_lora.py

[ -f lora/config.json ] || cat > lora/config.json <<'JSON'
{
  "base_model": "models/heavy_model/deepseek-llm-7b-base.Q4_K_M.gguf",
  "adapter_dir": "lora/adapters/",
  "epochs": 3,
  "batch_size": 8,
  "learning_rate": 1e-4
}
JSON
echo "[+] lora skeleton: lora/train_lora.py, lora/config.json"

# 4) CLI train command
mkdir -p cli/commands
[ -f cli/commands/train.py ] || cat > cli/commands/train.py <<'PY'
# cli/commands/train.py - wrapper to trigger LoRA training
from pathlib import Path
def train():
    # Import and call lora.train_lora when implemented
    try:
        from lora import train_lora as trainer
    except Exception:
        # fallback to running script
        import subprocess, sys, os
        script = Path(__file__).resolve().parents[2] / "lora" / "train_lora.py"
        subprocess.run([sys.executable, str(script)])
        return
    trainer.main()
PY
echo "[+] cli command stub: cli/commands/train.py"

# 5) FAISS builder script (requires python deps, optional)
[ -f scripts/build_faiss_index.py ] || cat > scripts/build_faiss_index.py <<'PY'
#!/usr/bin/env python3
"""
scripts/build_faiss_index.py
Optional helper: builds a FAISS index from text files in memory/continuum.
Requires: pip install faiss-cpu sentence-transformers tqdm
Usage: python3 scripts/build_faiss_index.py --output memory/retrieval_index.faiss
"""
import argparse, pathlib, sys

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="memory/retrieval_index.faiss")
    args = parser.parse_args()
    try:
        import faiss
        from sentence_transformers import SentenceTransformer
        from tqdm import tqdm
    except Exception as e:
        print("Missing dependencies. Install with: pip install faiss-cpu sentence-transformers tqdm")
        sys.exit(1)

    model = SentenceTransformer("all-MiniLM-L6-v2")
    txts = []
    for p in pathlib.Path("memory/continuum").glob("**/*"):
        if p.is_file():
            txts.append(p.read_text(encoding="utf-8"))
    if not txts:
        print("No continuum texts found in memory/continuum/*. Nothing to index.")
        return

    embeddings = model.encode(txts, show_progress_bar=True)
    import numpy as np
    vecs = np.array(embeddings).astype('float32')
    dim = vecs.shape[1]
    index = faiss.IndexFlatL2(dim)
    index.add(vecs)
    faiss.write_index(index, args.output)
    print(f"FAISS index saved to {args.output}. Items indexed: {len(txts)}")

if __name__ == "__main__":
    main()
PY
chmod +x scripts/build_faiss_index.py
echo "[+] optional FAISS builder added: scripts/build_faiss_index.py (run after installing deps)"

# 6) ensure CLI nomisctl is executable
[ -f cli/nomisctl ] && chmod +x cli/nomisctl

# 7) update checks
mkdir -p checks
echo "[*] Fixer finished at $(date -u +"%Y-%m-%dT%H:%M:%SZ")" > checks/fix_report.txt
echo "created: models/fast_model/run_fast_model.sh, lora/train_lora.py, lora/config.json, cli/commands/train.py, scripts/build_faiss_index.py" >> checks/fix_report.txt
echo "[+] Done. See checks/fix_report.txt"
