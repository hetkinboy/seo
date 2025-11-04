# core/storage.py
from __future__ import annotations
import os, json

def save_record(data_dir: str, slug: str, payload: dict):
    os.makedirs(data_dir, exist_ok=True)
    path_json = os.path.join(data_dir, f"{slug}.json")
    with open(path_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    with open(os.path.join(data_dir, "records.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return path_json
