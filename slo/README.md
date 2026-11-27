# Stage 3 — SLOs, Burn-Rate Alerting, and Alertmanager

**Assignment:** SG/PA/DO-33
**Stage:** 3 of 4 — SLO implementation and multi-window burn-rate alerting

---

## SLO definitions

Three SLOs are implemented. All are project targets, not measured production baselines.

| SLO | Target | Error budget (30-day) | Service / endpoint |
|---|---:|---:|---|
| checkout-availability | 99.0% | 1.0% — ~432 min | frontend `POST /api/checkout` |
| frontend-availability | 99.5% | 0.5% — ~216 min | frontend all server spans |
| checkout-latency | 95.0% | 5.0% — ~2160 min | frontend `POST /api/checkout` |

### Span selector rationale

The `checkout` service emits only `SPAN_KIND_CLIENT` spans to Prometheus in this
deployment. The user-facing checkout operation is measured at the `frontend` service
boundary using `span_name="POST /api/checkout"` with `span_kind=SPAN_KIND_SERVER`.

### Latency bucket note

The target is 500 ms. No `le="500"` histogram bucket exists in
`traces_span_metrics_duration_milliseconds_bucket`. The nearest lower bucket is
`le="400"`, used as a conservative proxy. Requests between 400 ms and 500 ms are
counted as misses even though they would satisfy the original target. This is
intentional and documented for transparency.

---

## SLI expressions

### checkout-availability

```
error ratio = sum(rate(calls_total{service_name="frontend", span_kind="SPAN_KIND_SERVER",
                  span_name="POST /api/checkout", status_code="STATUS_CODE_ERROR"}[w]))
              /
              sum(rate(calls_total{service_name="frontend", span_kind="SPAN_KIND_SERVER",
                  span_name="POST /api/checkout"}[w]))
```

### frontend-availability

```
error ratio = sum(rate(calls_total{service_name="frontend", span_kind="SPAN_KIND_SERVER",
                  status_code="STATUS_CODE_ERROR"}[w]))
              /
              sum(rate(calls_total{service_name="frontend", span_kind="SPAN_KIND_SERVER"}[w]))
```

### checkout-latency

```
error ratio = (sum(rate(duration_bucket{..., le="+Inf"}[w]))
               - sum(rate(duration_bucket{..., le="400"}[w])))
              /
              sum(rate(duration_bucket{..., le="+Inf"}[w]))
```

---

## Burn-rate thresholds

| SLO | Error budget | Fast-burn (14.4x) | Slow-burn (3x) |
|---|---:|---:|---:|
| checkout-availability | 0.010 | 0.1440 | 0.0300 |
| frontend-availability | 0.005 | 0.0720 | 0.0150 |
| checkout-latency | 0.050 | 0.7200 | 0.1500 |

Fast burn: 5m + 1h windows, `for: 2m`, severity `page`
Slow burn: 30m + 6h windows, `for: 15m`, severity `ticket`

---

## File structure

```
slo/
├── sloth/
│   ├── checkout-availability.yaml   Sloth v0.11.0 SLO spec
│   ├── checkout-latency.yaml        Sloth v0.11.0 SLO spec
│   └── frontend-availability.yaml   Sloth v0.11.0 SLO spec
├── rules/
│   ├── recording_rules.yml          Generated recording rules (3 groups, 18 rules)
│   └── alerting_rules.yml           Generated alerting rules (3 groups, 6 alerts)
├── alertmanager/
│   ├── alertmanager.yml             Alertmanager config (reference)
│   ├── alertmanager-values.yaml     Helm values for alertmanager chart
│   └── webhook-echo.yaml            Webhook receiver Deployment + Service
├── testing/
│   ├── inject-test-alerts.py        Injects/removes test override rules
│   ├── patch-slowburn-for.py        Shortens/restores slow-burn for: duration
│   └── test-instructions.md        Manual testing guide
└── backups/
    ├── patch-prometheus-rules.py           Patches recording/alerting keys
    ├── patch-prometheus-alertmanager.py    Injects alerting: block into prometheus.yml
    └── prometheus-configmap-*.yaml         ConfigMap backups
```

---

## Deployment

### Rules loaded into Prometheus

Rules are stored in the `prometheus` ConfigMap (namespace `otel-demo`) under keys
`recording_rules.yml` and `alerting_rules.yml`, which are already declared in
`rule_files` in `prometheus.yml`.

Apply with:
```powershell
cd E:\Shreik\sre-platform
python slo\backups\patch-prometheus-rules.py
kubectl rollout restart deployment/prometheus -n otel-demo
```

### Alertmanager

Installed via Helm:
```powershell
helm install alertmanager prometheus-community/alertmanager \
  --namespace otel-demo \
  --values slo\alertmanager\alertmanager-values.yaml \
  --version 1.13.0
```

Prometheus pointed at Alertmanager:
```powershell
python slo\backups\patch-prometheus-alertmanager.py
```

### Webhook receiver

Already deployed as part of the otel-demo namespace:
```powershell
kubectl apply -f slo\alertmanager\webhook-echo.yaml
```

---

## Routing

| Severity | Receiver | Endpoint | Behaviour |
|---|---|---|---|
| `page` | page-receiver | `/page` | Simulated on-call page |
| `ticket` | ticket-receiver | `/ticket` | Simulated ticket creation |
| other | null-receiver | — | Silently dropped |

Inhibit rule: if a `page` alert is firing for the same `slo`+`service`, the
corresponding `ticket` alert is suppressed to avoid duplicate noise.

---

## Verification results

### Rule groups loaded (6 total, all health: ok)

| Group | File | Rules |
|---|---|---|
| sloth-slo-checkout-availability | recording_rules.yml | 6 recording |
| sloth-slo-frontend-availability | recording_rules.yml | 6 recording |
| sloth-slo-checkout-latency | recording_rules.yml | 6 recording |
| sloth-slo-alerts-checkout-availability | alerting_rules.yml | 2 alerting |
| sloth-slo-alerts-frontend-availability | alerting_rules.yml | 2 alerting |
| sloth-slo-alerts-checkout-latency | alerting_rules.yml | 2 alerting |

### Alertmanager discovery

```json
{"activeAlertmanagers": [{"url": "http://alertmanager.otel-demo.svc.cluster.local:9093/api/v2/alerts"}]}
```

### Fast-burn test (page route)

Test overrides injected constant error ratios above fast-burn thresholds.
All 3 fast-burn alerts (`CheckoutAvailabilityFastBurn`, `FrontendAvailabilityFastBurn`,
`CheckoutLatencyFastBurn`) transitioned to `firing` within 2 minutes.
Alertmanager delivered `POST /page` notifications to `webhook-echo` with
`receiver: page-receiver`.

### Slow-burn test (ticket route)

`for: 15m` shortened to `for: 1m` for testing. All 3 slow-burn alerts
(`CheckoutAvailabilitySlowBurn`, `FrontendAvailabilitySlowBurn`,
`CheckoutLatencySlowBurn`) reached `firing` state. Alertmanager routed them to
`ticket-receiver`. Inhibit rules correctly suppressed ticket alerts where a
co-firing page alert existed for the same SLO.

### Cleanup

Test overrides removed. `for: 15m` restored. All alerts cleared (`alerts: []`).
All pods Running after cleanup.

---

## Simulation notice

All alert notifications are delivered to a local `webhook-echo` pod inside the
kind cluster. No real pages are sent. No real tickets are created. The
`simulation: "true"` label is present on all alert definitions.

---

## Stage 3 completion status

Completed and verified: 2026-11-27

Checklist:
- [x] 3 SLOs defined with SLI expressions and error budgets
- [x] Recording rules loaded into Prometheus (6 groups, 18 rules, all health:ok)
- [x] Alerting rules loaded into Prometheus (3 groups, 6 alerts, all health:ok)
- [x] Alertmanager installed (alertmanager-0 Running 1/1)
- [x] Prometheus discovers Alertmanager (activeAlertmanagers: 1)
- [x] Fast-burn page alerts fired and delivered to /page webhook
- [x] Slow-burn ticket alerts fired and routed to ticket-receiver
- [x] Inhibit rules suppressed ticket alerts when page alerts co-firing
- [x] Test overrides removed, all alerts cleared
- [x] All pods Running after cleanup
