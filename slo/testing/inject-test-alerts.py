"""
inject-test-alerts.py
SG/PA/DO-33 — Stage 3 alert testing

Injects a temporary ConfigMap key 'alerts' with override recording rules
that produce constant high error ratios, triggering fast-burn and slow-burn
alerts in Prometheus.

Run from E:\Shreik\sre-platform:
    python slo\testing\inject-test-alerts.py --inject
    python slo\testing\inject-test-alerts.py --remove

The 'alerts' key is already declared in rule_files as /etc/config/alerts,
so Prometheus will pick it up automatically after pod restart.
"""

import json
import os
import subprocess
import sys

# Test rules: constant values well above both fast-burn and slow-burn thresholds
# for all three SLOs simultaneously.
#
# checkout-availability fast-burn  threshold = 14.4 * 0.010 = 0.144  → inject 0.20
# frontend-availability fast-burn  threshold = 14.4 * 0.005 = 0.072  → inject 0.20
# checkout-latency      fast-burn  threshold = 14.4 * 0.050 = 0.720  → inject 0.80
#
# slow-burn thresholds are lower, so the same values also trigger slow-burn.
# The slow-burn alert has for:15m; we temporarily reduce it to for:1m via a
# separate patch (see instructions below).

TEST_RULES = """\
groups:
  - name: slo-test-overrides
    rules:
      - record: slo:sli_error:ratio_rate5m
        expr: vector(0.20)
        labels:
          slo: "checkout-availability"
          service: "checkout"
          test_override: "true"
      - record: slo:sli_error:ratio_rate1h
        expr: vector(0.20)
        labels:
          slo: "checkout-availability"
          service: "checkout"
          test_override: "true"
      - record: slo:sli_error:ratio_rate30m
        expr: vector(0.20)
        labels:
          slo: "checkout-availability"
          service: "checkout"
          test_override: "true"
      - record: slo:sli_error:ratio_rate6h
        expr: vector(0.20)
        labels:
          slo: "checkout-availability"
          service: "checkout"
          test_override: "true"
      - record: slo:sli_error:ratio_rate5m
        expr: vector(0.20)
        labels:
          slo: "frontend-availability"
          service: "frontend"
          test_override: "true"
      - record: slo:sli_error:ratio_rate1h
        expr: vector(0.20)
        labels:
          slo: "frontend-availability"
          service: "frontend"
          test_override: "true"
      - record: slo:sli_error:ratio_rate30m
        expr: vector(0.20)
        labels:
          slo: "frontend-availability"
          service: "frontend"
          test_override: "true"
      - record: slo:sli_error:ratio_rate6h
        expr: vector(0.20)
        labels:
          slo: "frontend-availability"
          service: "frontend"
          test_override: "true"
      - record: slo:sli_error:ratio_rate5m
        expr: vector(0.80)
        labels:
          slo: "checkout-latency"
          service: "checkout"
          test_override: "true"
      - record: slo:sli_error:ratio_rate1h
        expr: vector(0.80)
        labels:
          slo: "checkout-latency"
          service: "checkout"
          test_override: "true"
      - record: slo:sli_error:ratio_rate30m
        expr: vector(0.80)
        labels:
          slo: "checkout-latency"
          service: "checkout"
          test_override: "true"
      - record: slo:sli_error:ratio_rate6h
        expr: vector(0.80)
        labels:
          slo: "checkout-latency"
          service: "checkout"
          test_override: "true"
"""

EMPTY_RULES = """\
groups: []
"""

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PATCH_FILE = os.path.join(SCRIPT_DIR, "test-alert-patch.json")


def kubectl_patch(content):
    patch = {"data": {"alerts": content}}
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
    if result.returncode != 0:
        print("STDERR:", result.stderr.strip())


def main():
    if "--inject" in sys.argv:
        print("Injecting test override rules into ConfigMap key 'alerts'...")
        kubectl_patch(TEST_RULES)
        print("Restarting Prometheus to pick up new rules...")
        restart_prometheus()
        print()
        print("Wait ~60s, then check http://localhost:9090/alerts")
        print("Fast-burn alerts should appear as PENDING within 2 minutes.")
        print("Slow-burn alerts need for:15m (or patch alerting_rules.yml for:1m to test faster).")
        print()
        print("Watch webhook logs:")
        print("  kubectl logs -n otel-demo -l app=webhook-echo --tail=50 -f")
    elif "--remove" in sys.argv:
        print("Removing test override rules (restoring 'alerts' key to empty)...")
        kubectl_patch(EMPTY_RULES)
        print("Restarting Prometheus...")
        restart_prometheus()
        print("Test overrides removed.")
    else:
        print("Usage:")
        print("  python inject-test-alerts.py --inject   # add test overrides")
        print("  python inject-test-alerts.py --remove   # clean up")
        sys.exit(1)


if __name__ == "__main__":
    main()
