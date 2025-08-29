"""
LoRA training helper (best-effort). If transformers+peft present, attempts a minimal run (placeholder).
Otherwise writes an adapter stub to lora/adapters/.
"""
import os, json, time

OUT = os.path.join(os.path.dirname(__file__), "adapters", "lora_stub.json")

def save_stub(info):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    print("LoRA stub saved to", OUT)

def try_peft_train(data_dir, epochs=1):
    try:
        from transformers import AutoTokenizer, AutoModelForCausalLM
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training, set_peft_model_state_dict
        print("PEFT available — but full training pipeline requires careful setup; writing stub.")
        # We do not actually run heavy training here; write metadata stub
        info = {"trained_on": data_dir, "epochs": epochs, "note": "PEFT pipeline not executed in stub mode"}
        save_stub(info)
        return True
    except Exception as e:
        print("PEFT/train path not available:", e)
        return False

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="../memory/continuum")
    parser.add_argument("--epochs", type=int, default=1)
    args = parser.parse_args()
    ok = try_peft_train(args.data, args.epochs)
    if not ok:
        save_stub({"trained_on": args.data, "epochs": args.epochs, "stub": True})
