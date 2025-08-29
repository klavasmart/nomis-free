#!/usr/bin/env python3
import argparse
from architect.deepseek_engine import DeepseekEngine

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--prompt", required=False, default="Сделай шаблон модуля для nomis_project/agent")
    p.add_argument("--memory", default="./memory/architect")
    p.add_argument("--model", default="/models/deepseek-coder.gguf")
    args = p.parse_args()

    eng = DeepseekEngine(args.model, args.memory)
    out = eng.architect_ask(args.prompt)
    print("--- RESPONSE ---")
    print(out)

if __name__ == '__main__':
    main()
