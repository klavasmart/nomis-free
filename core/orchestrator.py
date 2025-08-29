import threading, time
from core.memory_proxy import MemoryProxy
from pathlib import Path
import traceback

BASE = Path(__file__).resolve().parent.parent

# Lazy model loaders: try to use local transformers models, else fallback to stubs
class _FastModel:
    def __init__(self):
        self._loaded = False
        self.model = None
        self.tokenizer = None
    def load(self):
        if self._loaded: return
        try:
            from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline
            # try to load local folder if exists, else do nothing
            model_dir = BASE / "models" / "fast_model"
            if (model_dir).exists() and any(model_dir.iterdir()):
                self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
                self.model = AutoModelForCausalLM.from_pretrained(str(model_dir))
                self.generator = pipeline("text-generation", model=self.model, tokenizer=self.tokenizer, device=-1)
            else:
                self.generator = None
            self._loaded = True
        except Exception:
            self._loaded = True
            self.generator = None

    def generate_fast(self, text, persona, context):
        self.load()
        if getattr(self, "generator", None):
            try:
                inp = persona + "\\nContext:\\n" + "\\n".join(context[-6:])
                r = self.generator(inp + "\\nUser: " + text, max_length=128, num_return_sequences=1)
                return r[0]["generated_text"]
            except Exception:
                pass
        # fallback
        return f"[Fast-Path] {text}"

class _HeavyModel:
    def __init__(self):
        self._loaded = False
        self.generator = None
    def load(self):
        if self._loaded: return
        try:
            from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline
            model_dir = BASE / "models" / "heavy_model"
            if model_dir.exists() and any(model_dir.iterdir()):
                tokenizer = AutoTokenizer.from_pretrained(str(model_dir))
                model = AutoModelForCausalLM.from_pretrained(str(model_dir))
                self.generator = pipeline("text-generation", model=model, tokenizer=tokenizer, device=-1)
            else:
                self.generator = None
            self._loaded = True
        except Exception:
            self._loaded = True
            self.generator = None

    def generate_heavy(self, text, persona, context):
        self.load()
        if getattr(self, "generator", None):
            try:
                inp = persona + "\\nContext:\\n" + "\\n".join(context[-12:])
                r = self.generator(inp + "\\nUser: " + text, max_length=512, num_return_sequences=1)
                return "[DeepEcho Heavy-Path] " + r[0]["generated_text"]
            except Exception:
                pass
        # fallback heavy
        short_hist = " / ".join(context[-3:]) if context else ""
        return f"[DeepEcho Heavy-Path] {persona.splitlines()[0]} → {text}. Вспоминая прошлое: {short_hist}"

class Orchestrator:
    def __init__(self):
        self.memory = MemoryProxy()
        self.persona = self._load_persona()
        self.fast = _FastModel()
        self.heavy = _HeavyModel()

    def _load_persona(self):
        pfile = BASE / "core" / "persona.txt"
        if pfile.exists():
            return pfile.read_text(encoding="utf-8")
        return "Nomis — Архитектор Naura."

    def decide_path(self, user_input, preferred=None):
        if preferred in ("heavy","fast"):
            return preferred
        low = user_input.lower()
        if any(w in low for w in ("почему","помоги","помогите","объясни","глубок")):
            return "heavy"
        return "fast"

    def talk(self, user_input, path=None):
        path = self.decide_path(user_input, preferred=path)
        self.memory.add_short("user", user_input)
        # retrieval top-3
        retrieval = []
        try:
            retrieval = self.memory.retrieval_by_vector(user_input, topk=3)
        except Exception:
            retrieval = []
        context = self.memory.get_short_context(limit=8)
        # inject retrieval snippets into context for heavy
        if path == "fast":
            resp = self.fast.generate_fast(user_input, self.persona, context + [r.get("snippet","") for r in retrieval])
            self.memory.add_short("assistant_draft", resp)
            # background heavy refine
            threading.Thread(target=self._heavy_refine, args=(user_input, ), daemon=True).start()
            return resp
        else:
            resp = self.heavy.generate_heavy(user_input, self.persona, context + [r.get("snippet","") for r in retrieval])
            self.memory.add_short("assistant", resp)
            return resp

    def _heavy_refine(self, user_input):
        try:
            context = self.memory.get_short_context(limit=12)
            retrieval = self.memory.retrieval_by_vector(user_input, topk=5)
            resp = self.heavy.generate_heavy(user_input, self.persona, context + [r.get("snippet","") for r in retrieval])
            self.memory.add_short("assistant", resp)
        except Exception:
            pass

if __name__ == "__main__":
    orch = Orchestrator()
    print(orch.talk("тест: почему так?", path="fast"))
