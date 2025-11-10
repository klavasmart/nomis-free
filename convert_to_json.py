#!/usr/bin/env python3
import json

INPUT_FILE = "/root/nomis_project/file_structure_interactions.txt"
OUTPUT_FILE = "/root/nomis_project/nomis_architecture.json"

architecture = {}
current_block = None

with open(INPUT_FILE) as f:
    for line in f:
        line = line.strip()
        if line.startswith("---") and line.endswith("---"):
            current_block = line.strip("- ").upper()
            architecture[current_block] = []
        elif line.startswith("/root/nomis_project"):
            file_entry = {"path": line, "comment": "",
                "status": "", "interacts_with": []}
            architecture[current_block].append(file_entry)
        elif line.startswith("Comment:"):
            file_entry["comment"] = line.replace("Comment:", "").strip()
        elif line.startswith("Status:"):
            file_entry["status"] = line.replace("Status:", "").strip()
        elif line.startswith("Interacts with:"):
            file_entry["interacts_with"] = []
        elif line.startswith("-") and "file_entry" in locals():
            file_entry["interacts_with"].append(line.strip("- ").strip())

with open(OUTPUT_FILE, "w") as f:
    json.dump(architecture, f, indent=4)

print(f"[INFO] Nomis architecture JSON saved to {OUTPUT_FILE}")
