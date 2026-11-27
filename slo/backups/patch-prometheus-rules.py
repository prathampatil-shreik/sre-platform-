"""
patch-prometheus-rules.py
SG/PA/DO-33 — Stage 3

Reads recording_rules.yml and alerting_rules.yml from slo/rules/,
writes a JSON strategic-merge patch file, then calls kubectl patch.

Run from E:\Shreik\sre-platform:
    python slo\backups\patch-prometheus-rules.py
"""

import json
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT  = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))

REC_FILE   = os.path.join(REPO_ROOT, "slo", "rules", "recording_rules.yml")
ALE_FILE   = os.path.join(REPO_ROOT, "slo", "rules", "alerting_rules.yml")
PATCH_FILE = os.path.join(SCRIPT_DIR, "prometheus-rules-patch.json")

def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def main():
    for p in (REC_FILE, ALE_FILE):
        if not os.path.exists(p):
            print(f"ERROR: file not found: {p}")
            sys.exit(1)

    rec = read(REC_FILE)
    ale = read(ALE_FILE)

    print(f"recording_rules.yml : {len(rec)} bytes")
    print(f"alerting_rules.yml  : {len(ale)} bytes")

    patch = {"data": {"recording_rules.yml": rec, "alerting_rules.yml": ale}}

    with open(PATCH_FILE, "w", encoding="utf-8") as f:
        json.dump(patch, f, ensure_ascii=False)

    print(f"Patch file written  : {PATCH_FILE}")

    cmd = [
        "kubectl", "patch", "configmap", "prometheus",
        "--namespace", "otel-demo",
        "--type", "merge",
        "--patch-file", PATCH_FILE,
    ]
    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    print(result.stdout.strip())
    if result.returncode != 0:
        print("STDERR:", result.stderr.strip())
        sys.exit(result.returncode)
    print("Patch applied successfully.")

if __name__ == "__main__":
    main()
