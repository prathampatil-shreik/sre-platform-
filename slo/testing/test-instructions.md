# Stage 3 Testing — SLO Burn-Rate Alert Verification
# Assignment: SG/PA/DO-33
#
# This file documents how to verify that:
#   1. Recording rules are loaded and producing values.
#   2. Fast-burn alerts fire and reach the page receiver.
#   3. Slow-burn alerts fire and reach the ticket receiver.
#   4. Alertmanager routing is correct.
#
# Prerequisites:
#   - Prometheus port-forward active on 9090
#   - Alertmanager port-forward active on 9093
#   - webhook-echo pod running in otel-demo namespace

# ---------------------------------------------------------------------------
# STEP 1 — Verify recording rules are loaded
# ---------------------------------------------------------------------------
# In the Prometheus port-forward window, open:
#   http://localhost:9090/rules
# You should see three rule groups:
#   sloth-slo-checkout-availability
#   sloth-slo-frontend-availability
#   sloth-slo-checkout-latency
# All rules should show state=OK (green).
#
# Or query via API:
#   Invoke-WebRequest -Uri 'http://localhost:9090/api/v1/rules' -UseBasicParsing |
#     ConvertFrom-Json | Select-Object -ExpandProperty data |
#     Select-Object -ExpandProperty groups | Select-Object name, lastEvaluation

# ---------------------------------------------------------------------------
# STEP 2 — Verify recording rule values
# ---------------------------------------------------------------------------
# Run these in the Prometheus UI (http://localhost:9090/graph):
#
#   slo:sli_error:ratio_rate5m{slo="checkout-availability"}
#   slo:sli_error:ratio_rate5m{slo="frontend-availability"}
#   slo:sli_error:ratio_rate5m{slo="checkout-latency"}
#
# Expected: numeric values between 0 and 1.
# If the result is "no data", the underlying metric selectors need checking.

# ---------------------------------------------------------------------------
# STEP 3 — Trigger a fast-burn alert (controlled test)
#
# Strategy: inject a temporary recording rule that overrides the 5m and 1h
# error ratios to a value above the fast-burn threshold, wait for the alert
# to fire, verify it reaches the webhook, then remove the override.
#
# We do this by adding a test rule group to the prometheus ConfigMap that
# produces a constant high error ratio. This does NOT affect the application.
# ---------------------------------------------------------------------------

# 3a. Add the test override rules to the ConfigMap.
#     Run this in any PowerShell window (no port-forward needed):

$testRules = @"
groups:
  - name: slo-test-fast-burn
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
"@

# 3b. Patch the ConfigMap to add the test rules into the 'alerting_rules.yml'
#     key. We use kubectl patch with a JSON merge.
#     NOTE: The actual patch command is in the deployment section below.
#     See STEP 5 for the full kubectl patch command.

# ---------------------------------------------------------------------------
# STEP 4 — Verify alert in Prometheus
# ---------------------------------------------------------------------------
# After patching and reloading Prometheus, check:
#   http://localhost:9090/alerts
# The CheckoutAvailabilityFastBurn alert should appear as PENDING, then
# transition to FIRING after the 'for: 2m' duration.

# ---------------------------------------------------------------------------
# STEP 5 — Verify notification in webhook-echo logs
# ---------------------------------------------------------------------------
# Run in any PowerShell window:
#
#   kubectl logs -n otel-demo -l app=webhook-echo --tail=50 -f
#
# You should see a JSON POST body from Alertmanager containing:
#   "receiver": "page-receiver"
#   "alerts": [{"labels": {"severity": "page", "slo": "checkout-availability"}}]

# ---------------------------------------------------------------------------
# STEP 6 — Verify Alertmanager received the alert
# ---------------------------------------------------------------------------
# Port-forward Alertmanager in a separate window:
#   kubectl port-forward svc/alertmanager 9093:9093 -n otel-demo
#
# Then open: http://localhost:9093
# The alert should appear in the Alertmanager UI under the page-receiver group.

# ---------------------------------------------------------------------------
# STEP 7 — Test slow-burn routing
# ---------------------------------------------------------------------------
# Add a similar override for the 30m and 6h windows above the 3x threshold:
#   slo:sli_error:ratio_rate30m > 0.030 (3 * 0.010)
#   slo:sli_error:ratio_rate6h  > 0.030
# The CheckoutAvailabilitySlowBurn alert will enter PENDING for 15 minutes
# before firing. To speed up testing, temporarily reduce 'for: 15m' to
# 'for: 1m' in the alerting_rules.yml, reload, verify, then restore.

# ---------------------------------------------------------------------------
# STEP 8 — Clean up test overrides
# ---------------------------------------------------------------------------
# Remove the test_override rules from the ConfigMap and reload Prometheus.
# Verify the alerts return to inactive state.
# Restore 'for: 15m' on the slow-burn alert if it was changed.

# ---------------------------------------------------------------------------
# STEP 9 — Verify existing dashboards still work
# ---------------------------------------------------------------------------
# Open Grafana: http://localhost:8080/grafana
# Check that the RED dashboard (sre-red) and USE dashboard (sre-use) still
# load and show data. The SLO rules do not modify any scrape jobs.
