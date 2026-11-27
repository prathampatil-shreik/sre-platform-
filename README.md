# SRE on Kubernetes — Stage 1: Local Cluster and OpenTelemetry Demo

**Assignment:** SG/PA/DO-33  
**Issue date:** 23 November 2026  
**Stage:** 1 of 4 — Local Kubernetes setup and microservices deployment

---

## Project overview

This project implements Site Reliability Engineering practices on a local Kubernetes cluster.
Stage 1 establishes the foundation: a three-node kind cluster running the official
OpenTelemetry Demo application with its full observability stack.

Later stages add SLOs with burn-rate alerts, Argo Rollouts canary deployments, and chaos experiments.

---

## Architecture

```
Windows host (Docker Desktop)
└── kind cluster: sre-lab (3 nodes)
    └── namespace: otel-demo
        ├── Microservices (25 services)
        │   accounting, ad, agent, cart, chatbot, checkout, currency,
        │   email, flagd, fraud-detection, frontend, frontend-proxy,
        │   image-provider, kafka, load-generator, mcp, opamp-server,
        │   payment, product-catalog, quote, recommendation, shipping,
        │   telemetry-docs, valkey-cart, astronomy-db
        │
        └── Observability stack
            ├── OTel Collector (DaemonSet, 2 agents)  — receives OTLP, exports to all backends
            ├── Prometheus                             — metrics backend
            ├── Grafana                                — dashboards
            ├── Jaeger                                 — distributed traces
            └── OpenSearch                             — log storage
```

Telemetry flow:

```
Services --OTLP--> OTel Collector --traces--> Jaeger
                                 --metrics-> Prometheus
                                 --logs----> OpenSearch
                                             (Grafana reads all three)
```

---

## Prerequisites

| Tool | Version used | Install |
|---|---|---|
| Docker Desktop | Linux containers | https://www.docker.com/products/docker-desktop |
| kind | v0.33.0 | https://kind.sigs.k8s.io/docs/user/quick-start/ |
| kubectl | v1.34.1 | https://kubernetes.io/docs/tasks/tools/ |
| Helm | v3.16.4 | https://helm.sh/docs/intro/install/ |
| Git | v2.52.0 | https://git-scm.com/ |

**Minimum resources:**

- RAM: 15 GB system, 7.5 GiB Docker Desktop allocation
- Disk: 10 GB free for container images

---

## Repository structure

```
sre-platform/
├── cluster/
│   ├── kind-config.yaml        kind cluster definition (3 nodes)
│   └── create-cluster.ps1      cluster creation script
├── observability/
│   ├── demo-default-values.yaml  official chart defaults (reference only, do not modify)
│   └── demo-values.yaml          custom overrides for local deployment
├── slo/                        Stage 2
├── rollouts/                   Stage 3
├── chaos/                      Stage 4
├── screenshots/                evidence
└── README.md
```

---

## Step 1 — Create the kind cluster

```powershell
cd E:\Shreik\sre-platform
kubectl config get-contexts   # confirm no unwanted context is active
kind create cluster --config cluster\kind-config.yaml --name sre-lab
kubectl config use-context kind-sre-lab
kubectl get nodes
```

Expected output — all three nodes `Ready`:

```
NAME                    STATUS   ROLES           AGE   VERSION
sre-lab-control-plane   Ready    control-plane   ...   v1.37.0
sre-lab-worker          Ready    <none>          ...   v1.37.0
sre-lab-worker2         Ready    <none>          ...   v1.37.0
```

---

## Step 2 — Create the namespace

```powershell
kubectl create namespace otel-demo
kubectl get namespace otel-demo
```

---

## Step 3 — Add the Helm repository

```powershell
helm repo add open-telemetry https://open-telemetry.github.io/opentelemetry-helm-charts
helm repo update
helm search repo open-telemetry/opentelemetry-demo --versions | Select-Object -First 5
```

Chart used: `open-telemetry/opentelemetry-demo` version `0.42.8` (app version `3.1.0`).

---

## Step 4 — Save the chart defaults (reference copy)

```powershell
helm show values open-telemetry/opentelemetry-demo --version 0.42.8 `
  > observability\demo-default-values.yaml
```

This file is a read-only reference. Never edit it.

---

## Step 5 — Deploy with custom values

The custom values file `observability\demo-values.yaml` contains only the overrides
that differ from chart defaults:

| Override | Default | Custom | Reason |
|---|---|---|---|
| `components.load-generator.resources.limits.memory` | 1500Mi | 500Mi | 5 Locust users need far less |
| `components.load-generator.envOverrides[LOCUST_BROWSER_TRAFFIC_ENABLED]` | true | false | Reduces CPU/memory pressure |
| `components.firepit.enabled` | false | false | Explicit, kept disabled |
| `opensearch.resources.limits.memory` | 1100Mi | 1500Mi | Prevents OOMKill (see Troubleshooting) |

**Safety check — always verify context before deploying:**

```powershell
kubectl config current-context   # must print: kind-sre-lab
```

**Install:**

```powershell
helm install otel-demo open-telemetry/opentelemetry-demo `
  --version 0.42.8 `
  --namespace otel-demo `
  --values .\observability\demo-values.yaml `
  --timeout 15m `
  --wait
```

> First install pulls ~25 container images. If the 15-minute timeout is exceeded,
> run `helm upgrade` with the same flags — the images will already be cached.

**Upgrade (after values changes):**

```powershell
helm upgrade otel-demo open-telemetry/opentelemetry-demo `
  --version 0.42.8 `
  --namespace otel-demo `
  --values .\observability\demo-values.yaml `
  --timeout 8m `
  --wait
```

---

## Step 6 — Verify the deployment

### Helm release

```powershell
helm list --namespace otel-demo
```

Expected: `STATUS: deployed`, `REVISION: 3`.

### All workloads

```powershell
kubectl get deployments,statefulsets,daemonsets -n otel-demo
```

Expected:
- 28 Deployments: all `1/1`
- 1 StatefulSet (opensearch): `1/1`
- 1 DaemonSet (otel-collector-agent): `2/2`

### All pods

```powershell
kubectl get pods -n otel-demo
```

Expected: all pods `Running`, 0 restarts (opensearch may show a few restarts from
initial startup before the memory limit was raised — see Troubleshooting).

---

## Step 7 — Access the application

Start port-forwarding in a separate PowerShell window:

```powershell
kubectl --namespace otel-demo port-forward svc/frontend-proxy 8080:8080
```

| UI | URL |
|---|---|
| Demo shop | http://localhost:8080/ |
| Grafana | http://localhost:8080/grafana/ |
| Jaeger traces | http://localhost:8080/jaeger/ui/ |
| Feature flags | http://localhost:8080/feature/ |
| Chatbot | http://localhost:8080/chatbot/ |
| Telemetry docs | http://localhost:8080/telemetry/ |

For direct Prometheus access:

```powershell
kubectl --namespace otel-demo port-forward svc/prometheus 9090:9090
# then open http://localhost:9090
```

---

## Step 8 — Verify telemetry ingestion

### Prometheus — application metrics

```powershell
# In a separate window with prometheus port-forward active on 9090:
Invoke-WebRequest -Uri 'http://localhost:9090/api/v1/label/service_name/values' `
  -UseBasicParsing | ConvertFrom-Json | Select-Object -ExpandProperty data
```

Expected: 29 service names including all demo microservices.

### Jaeger — distributed traces

```powershell
Invoke-WebRequest -Uri 'http://localhost:8080/jaeger/ui/api/services' `
  -UseBasicParsing | ConvertFrom-Json | Select-Object -ExpandProperty data
```

Expected: 23+ service names with active traces.

### OpenSearch — log ingestion

```powershell
# In a separate window with opensearch port-forward active on 9200:
kubectl --namespace otel-demo port-forward svc/opensearch 9200:9200
Invoke-WebRequest -Uri 'http://localhost:9200/_cat/indices?v' -UseBasicParsing |
  Select-Object -ExpandProperty Content
```

Expected: `otel-logs-YYYY-MM-DD` index with `docs.count > 0`.

---

## Troubleshooting

### OpenSearch OOMKilled (Exit Code 137)

**Symptom:** `opensearch-0` repeatedly restarts with `Reason: OOMKilled`.

**Root cause:** OpenSearch 3.8.0 requires memory beyond the JVM heap for Lucene native
caches, plugin overhead, and OS page cache. With `-Xms400m -Xmx400m` the JVM alone
uses ~400 MiB; native overhead pushes total RSS above the default 1100Mi pod limit.

**Fix:** Raise the pod memory limit to 1500Mi in `demo-values.yaml`:

```yaml
opensearch:
  resources:
    limits:
      memory: 1500Mi
```

Then run `helm upgrade` as shown in Step 5.

**Verification:** After upgrade, `opensearch-0` should show `1/1 Running` with 0 new
restarts and survive past 5 minutes without being killed.

### Helm install timeout on first run

**Symptom:** `Error: INSTALLATION FAILED: context deadline exceeded`

**Cause:** Docker is pulling ~25 large images for the first time.

**Fix:** Run `helm upgrade` with the same flags. Images are cached; the upgrade
will complete within the timeout.

### kubeletstats TLS error in Collector logs

**Symptom:** `x509: cannot validate certificate for ... because it doesn't contain any IP SANs`

**Cause:** kind clusters use self-signed certificates without IP SANs for the kubelet API.
This only affects the `kubeletstats` receiver (node-level metrics).

**Impact:** Application telemetry (traces, metrics, logs from demo services) is unaffected.
This is a known kind limitation and does not need to be fixed for Stage 1.

### Wrong kubectl context

**Symptom:** Commands affect the wrong cluster.

**Fix:**

```powershell
kubectl config use-context kind-sre-lab
kubectl config current-context   # verify output: kind-sre-lab
```

---

## Resource considerations

| Component | Memory limit | Notes |
|---|---|---|
| OpenSearch | 1500Mi | Raised from default 1100Mi to prevent OOMKill |
| load-generator | 500Mi | Reduced from default 1500Mi; 5 users need far less |
| Kafka | 700Mi | Default; JVM heap set to 400m via KAFKA_HEAP_OPTS |
| Jaeger | 600Mi | Default; in-memory trace storage |
| Prometheus | 512Mi | Default |
| Grafana | 500Mi | Default |
| OTel Collector | 400Mi per node | Default; DaemonSet runs on both workers |

Total memory limits (enabled components): ~9.5 GiB  
Typical working set: ~5–6 GiB (limits are ceilings, not reservations)

---

## Cleanup

To delete the cluster and all resources:

```powershell
kind delete cluster --name sre-lab
```

To uninstall only the Helm release (keeps the cluster):

```powershell
helm uninstall otel-demo --namespace otel-demo
kubectl delete namespace otel-demo
```

---

## Stage 1 completion evidence

See `screenshots/` for:

1. `01-cluster-nodes.png` — three kind nodes Ready
2. `02-helm-release.png` — Helm release status deployed
3. `03-all-pods.png` — all 31 pods Running
4. `04-frontend.png` — demo shop UI
5. `05-grafana.png` — Grafana dashboard
6. `06-jaeger-traces.png` — distributed traces
7. `07-prometheus-targets.png` — Prometheus scrape targets
8. `08-opensearch-index.png` — otel-logs index with documents
