"""
patch-prometheus-alertmanager.py
SG/PA/DO-33 — Stage 3

Reads the live prometheus.yml from the ConfigMap, injects an alerting:
block pointing at the alertmanager service, writes a patch file, and
applies it with kubectl patch.

Run from E:\Shreik\sre-platform:
    python slo\backups\patch-prometheus-alertmanager.py
"""

import json
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PATCH_FILE = os.path.join(SCRIPT_DIR, "prometheus-alertmanager-patch.json")

ALERTING_BLOCK = """\
alerting:
  alertmanagers:
    - static_configs:
        - targets:
            - alertmanager.otel-demo.svc.cluster.local:9093
"""


def kubectl_get_prometheus_yml():
    result = subprocess.run(
        ["kubectl", "get", "configmap", "prometheus",
         "--namespace", "otel-demo",
         "-o", "jsonpath={.data.prometheus\\.yml}"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print("ERROR reading ConfigMap:", result.stderr.strip())
        sys.exit(1)
    return result.stdout


def main():
    prom_yml = kubectl_get_prometheus_yml()

    if "alertmanagers:" in prom_yml:
        print("alerting block already present in prometheus.yml — nothing to do.")
        return

    # Insert the alerting block right before the first scrape_configs: line
    if "scrape_configs:" not in prom_yml:
        print("ERROR: could not find 'scrape_configs:' anchor in prometheus.yml")
        sys.exit(1)

    patched = prom_yml.replace(
        "scrape_configs:",
        ALERTING_BLOCK + "scrape_configs:",
        1
    )

    patch = {"data": {"prometheus.yml": patched}}
    with open(PATCH_FILE, "w", encoding="utf-8") as f:
        json.dump(patch, f, ensure_ascii=False)

    print(f"Patch file written: {PATCH_FILE}")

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

    print("Alertmanager endpoint added to prometheus.yml.")
    print("Restarting Prometheus...")
    subprocess.run(
        ["kubectl", "rollout", "restart", "deployment/prometheus",
         "--namespace", "otel-demo"],
        capture_output=True, text=True
    )
    print("Done. Wait ~30s then check http://localhost:9090/status for Alertmanager.")


if __name__ == "__main__":
    main()
