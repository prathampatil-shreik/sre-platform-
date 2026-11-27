"""
patch-slowburn-for.py
SG/PA/DO-33 - Stage 3 slow-burn test helper

Temporarily patches the alerting_rules.yml ConfigMap key to change
slow-burn alert 'for: 15m' to 'for: 1m' so the alert fires quickly
during testing. Run --restore to put 15m back.

Run from E:\\Shreik\\sre-platform:
    python slo\\testing\\patch-slowburn-for.py --shorten
    python slo\\testing\\patch-slowburn-for.py --restore
"""

import json
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT  = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
ALE_FILE   = os.path.join(REPO_ROOT, "slo", "rules", "alerting_rules.yml")
PATCH_FILE = os.path.join(SCRIPT_DIR, "slowburn-for-patch.json")


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def kubectl_patch(content):
    patch = {"data": {"alerting_rules.yml": content}}
    with open(PATCH_FILE, "w", encoding="utf-8") as f:
        json.dump(patch, f, ensure_ascii=False)
    cmd = [
        "kubectl", "patch", "configmap", "prometheus",
        "--namespace", "otel-demo",
        "--type", "merge",
        "--patch-file", PATCH_FILE,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    print(result.stdout.strip())
    if result.returncode != 0:
        print("STDERR:", result.stderr.strip())
        sys.exit(result.returncode)


def restart_prometheus():
    cmd = [
        "kubectl", "rollout", "restart",
        "deployment/prometheus",
        "--namespace", "otel-demo",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    print(result.stdout.strip())


def main():
    original = read(ALE_FILE)

    if "--shorten" in sys.argv:
        modified = original.replace("for: 15m", "for: 1m")
        if "for: 1m" not in modified:
            print("ERROR: could not find 'for: 15m' in alerting_rules.yml")
            sys.exit(1)
        print("Patching slow-burn for:15m -> for:1m for testing...")
        kubectl_patch(modified)
        restart_prometheus()
        print("Done. Slow-burn alerts will now fire after 1 minute of PENDING.")
    elif "--restore" in sys.argv:
        print("Restoring slow-burn for:15m (original value)...")
        kubectl_patch(original)
        restart_prometheus()
        print("Restored.")
    else:
        print("Usage:")
        print("  python patch-slowburn-for.py --shorten   # for testing")
        print("  python patch-slowburn-for.py --restore   # restore production value")
        sys.exit(1)


if __name__ == "__main__":
    main()
