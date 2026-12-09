# Two-Tier Cloud-Native Web Application (TUVPYN)

## 1. Application Overview
This project implements and deploys a two-tier cloud-native web application on Kubernetes using Nginx, Python (Flask), Horizontal Pod Autoscaling (HPA), and Helm:
- **Nginx Frontend (`nginx-frontend`):** Serves a static HTML user interface and acts as a reverse proxy forwarding `/api/*` and `/health` requests to the Python backend via Kubernetes Service DNS.
- **Python Backend (`python-backend`):** A Flask REST API exposing `/api/message`, `/api/info`, `/api/compute`, and `/health`, running with 2 to 5 replicas managed by HPA.
- **Python Load Generator (`python-load-generator`):** Runs from the exact same Docker image with `APP_MODE=load-generator`, sending concurrent HTTP requests to `/api/compute` based on ConfigMap parameters to trigger CPU-based autoscaling.

## 2. Architecture

```text
+-------------------------+
| Browser / HTTP Client   |
+------------+------------+
             | HTTP (NodePort :32123)
             v
+-------------------------+      +-----------------------+
| Service: nginx-frontend |      | ConfigMap:            |
| (NodePort 80:32123)     |      | nginx-config          |
+------------+------------+      +-----------+-----------+
             |                               | mounted
             v                               v
+----------------------------------------------------+
| Deployment: nginx-frontend (1 replica)             |
+-------------------------+--------------------------+
                          | HTTP via K8s DNS (http://python-backend:5000)
                          v
+----------------------------------------------------+
| Service: python-backend (ClusterIP :5000)          |<---+
+-------------------------+--------------------------+    |
                          | Load-balanced traffic         | HTTP load
                          v                               | (/api/compute)
+----------------------------------------------------+    |
| Deployment: python-backend (2..5 replicas)         |    |
+-------------------------+--------------------------+    |
                          ^                               |
                          | scales (target CPU: 50%)      |
+-------------------------+--------------------------+    |
| HPA: python-hpa (min: 2, max: 5)                   |    |
+----------------------------------------------------+    |
                                                          |
+----------------------------------------------------+    |
| Deployment: python-load-generator (1 replica)      |----+
| (Same Docker image, APP_MODE=load-generator)       |
+-------------------------+--------------------------+
                          ^
                          | envFrom
+-------------------------+--------------------------+
| ConfigMap: load-generator-config                   |
+----------------------------------------------------+
```

All resources run inside the dedicated **`tuvpyn`** namespace.

## 3. Docker Image Creation
Both the backend and the load generator share the same Docker image (`ppeter1227/python-homework`), switching behavior via the `APP_MODE` environment variable (`server` vs. `load-generator`).

```bash
cd python-app
docker build --platform linux/amd64 -t ppeter1227/python-homework:1.0 .
docker push ppeter1227/python-homework:1.0
```

For the rolling update experiment (`v2.0`):
```bash
docker build --platform linux/amd64 -t ppeter1227/python-homework:2.0 .
docker push ppeter1227/python-homework:2.0
```

## 4. Kubernetes Deployment
All components were first tested using standalone Kubernetes YAML manifests (`ConfigMap`, `Deployment`, `Service`, `HorizontalPodAutoscaler`) in the `tuvpyn` namespace:

```bash
kubectl apply -f manifests/
kubectl get all -n tuvpyn
```

External access via NodePort:
```bash
curl [http://10.254.0.88:32123/](http://10.254.0.88:32123/)
curl [http://10.254.0.88:32123/api/message](http://10.254.0.88:32123/api/message)
curl [http://10.254.0.88:32123/api/info](http://10.254.0.88:32123/api/info)
curl "[http://10.254.0.88:32123/api/compute?seconds=3](http://10.254.0.88:32123/api/compute?seconds=3)"
```

## 5. Load Generation
The load generator reads its configuration from `load-generator-config` via `envFrom`:
- `BACKEND_URL`: Internal Kubernetes DNS address of the backend (`http://python-backend:5000`).
- `REQUEST_INTERVAL`: Pause in seconds between request batches.
- `COMPUTE_DURATION`: Duration (in seconds) requested from `/api/compute`.
- `CONCURRENT_REQUESTS`: Number of parallel worker threads (`ThreadPoolExecutor`) per batch.

Three load profiles were tested by updating the ConfigMap and restarting `python-load-generator`:
- **Low load:** `REQUEST_INTERVAL=15`, `COMPUTE_DURATION=1`, `CONCURRENT_REQUESTS=1` -> CPU utilization dropped to `1%–14%`, scaling replicas back down to 2.
- **Medium / High load:** `REQUEST_INTERVAL=1`, `COMPUTE_DURATION=5`, `CONCURRENT_REQUESTS=3` -> Backend Pod CPU consumption reached `412m–426m` (`279%/50%` average utilization), scaling replicas up to 5.

## 6. Resource Management
Configured requests and limits:
- **`python-backend`:** CPU `100m` request / `500m` limit; Memory `128Mi` request / `256Mi` limit.
- **`nginx-frontend`:** CPU `50m` request / `250m` limit; Memory `64Mi` request / `128Mi` limit.
- **`python-load-generator`:** CPU `50m` request / `200m` limit; Memory `64Mi` request / `128Mi` limit.

### Explanations
1. **Difference between CPU requests and CPU limits:** A CPU request is the guaranteed amount of CPU reserved for the container by the Kubernetes scheduler when placing the Pod on a node. A CPU limit is the hard upper ceiling on how much CPU time the container can consume.
2. **Exceeding the CPU limit:** CPU is a compressible resource; when a container tries to use more CPU than its limit, the Linux kernel (CFS quota) **throttles** its execution without terminating the container.
3. **Exceeding the memory limit:** Memory is non-compressible; if a container exceeds its memory limit, the kernel OOM (Out-Of-Memory) killer terminates the process (`OOMKilled`), and Kubernetes restarts the container.
4. **Why CPU requests are important for HPA:** HPA calculates CPU utilization as a percentage of the container's **CPU request** (`current CPU usage / CPU request * 100%`). Without a defined CPU request, HPA cannot compute utilization percentages.
5. **Component consuming the most CPU during high load:** The **`python-backend`** Pods consume the most CPU because they execute the prime-number calculation loop, whereas Nginx only proxies HTTP requests and the load generator waits on network I/O.

## 7. Horizontal Pod Autoscaling (HPA)
`python-hpa` (`autoscaling/v2`) targets `Deployment/python-backend` with `minReplicas: 2`, `maxReplicas: 5`, and `averageUtilization: 50` on CPU.

### Relationship between CPU requests, utilization, and scaling
Each `python-backend` container requests `100m` CPU, so the 50% target corresponds to `50m` per Pod. During high load, individual Pods reached `412m–426m` (`279%` average utilization across active Pods), prompting HPA to scale the Deployment from 2 to the configured cap of 5 replicas (`SuccessfulRescale`). Once the load generator was switched to low load, average CPU utilization fell to `1%–14%`, and after the stabilization window HPA scaled the Deployment back down to 2 replicas (`All metrics below target`).

## 8. Fault Tolerance
Deleting either a `python-backend` Pod or the `nginx-frontend` Pod resulted in immediate automatic replacement by Kubernetes, with zero permanent downtime.

### Explanations
- **Role of a Deployment:** Declaratively manages stateless Pods and ReplicaSets, handling desired replica counts, self-healing, and zero-downtime rolling updates.
- **Role of a ReplicaSet:** Ensures that the exact desired number of Pod replicas is running at all times, creating a new Pod whenever an existing one is deleted or crashes.
- **Role of a Service:** Provides a stable virtual IP (`ClusterIP` / `NodePort`) and DNS name (`python-backend`) that load-balances traffic only to healthy, ready Pods matching its label selector.
- **Why deleting a Pod does not permanently break the application:** Pods are designed to be ephemeral; the ReplicaSet controller immediately detects the missing Pod and schedules a replacement, while the Service routes requests to healthy replicas.
- **What happens to the HPA replica count when a Python Pod is deleted:** The HPA's target replica count remains unchanged during a single Pod deletion; the ReplicaSet immediately replaces the deleted Pod to match the current target, and HPA only recalculates the replica count if average CPU utilization changes afterward.

## 9. Helm Packaging & Automation
All Kubernetes resources are packaged into the **`TUVPYNHW`** Helm chart under `helm/webapp/`, parameterized via `helm/webapp/values.yaml`.

```bash
# Validate chart
helm lint helm/webapp

# Render manifests
helm template webapp helm/webapp --namespace tuvpyn

# Install or upgrade with a single command
./deploy.sh

# Inspect release
helm list -n tuvpyn
helm status webapp -n tuvpyn
helm get values webapp -n tuvpyn

# Uninstall release
helm uninstall webapp -n tuvpyn
```

**Effect of `helm uninstall`:** Running `helm uninstall webapp -n tuvpyn` removes all Kubernetes resources managed by the release (Deployments, Services, ConfigMaps, and HPA), while leaving the `tuvpyn` namespace intact so the application can be cleanly redeployed anytime using `./deploy.sh`.

## 10. Test Results

### Observed Endpoints & Load Balancing (`/api/message` & `/api/info`)
```text
{"application":"Kubernetes homework","message":"Hello from Python!"}
{"hostname":"python-backend-74d78fc8b9-xbvxj","version":"1.0"}
{"hostname":"python-backend-74d78fc8b9-x47mv","version":"1.0"}
{"hostname":"python-backend-74d78fc8b9-8ssff","version":"1.0"}
```

### CPU Consumption & HPA Scale-Up (`kubectl top pods` & `kubectl get hpa`)
```text
NAME                                     CPU(cores)   MEMORY(bytes)
nginx-frontend-7bdb897975-8bkcx          1m           4Mi
python-backend-74d78fc8b9-8ssff          38m          26Mi
python-backend-74d78fc8b9-bvtxm          412m         26Mi
python-backend-74d78fc8b9-ftpdp          1m           26Mi
python-backend-74d78fc8b9-x47mv          41m          26Mi
python-backend-74d78fc8b9-xbvxj          426m         26Mi
python-load-generator-67cdbf76d4-6n2q5   3m           26Mi

NAME         REFERENCE                   TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 279%/50%   2         5         5          109s
```

### Rolling Update to `python-homework:2.0`
```text
deployment "python-backend" successfully rolled out
{"application":"Kubernetes homework","message":"Hello from Python v2.0!"}
{"hostname":"python-backend-6d5c46bb98-bhdwn","version":"2.0"}
```

### Screenshots

#### 1. Nginx Frontend, Load Balancing & HPA Scale-Up
![Nginx Frontend and HPA Scale-Up](screenshots/01-frontend-and-hpa-scaleup.png)

#### 2. Fault Tolerance (Pod Deletion & Automatic Recovery)
![Fault Tolerance](screenshots/02-fault-tolerance.png)

#### 3. ConfigMap HTML Update & Rolling Update (`v2.0`)
![ConfigMap and Rolling Update](screenshots/03-configmap-and-rolling-update.png)

#### 4. Helm Validation, Deployment & Upgrade
![Helm Deploy and Upgrade](screenshots/04-helm-deploy-and-upgrade.png)

#### 5. HPA Full Lifecycle (Scale-Up to 5 & Scale-Down to 2 Replicas)
![HPA Scale-Up and Scale-Down](screenshots/05-hpa-scaleup-and-scaledown.png)

## 11. AI Usage Disclosure

Artificial Intelligence (AI) tools were used to assist in structuring, formatting, and refining this `README.md` documentation. All deployments, cluster configurations, load tests, and measurements were executed and verified manually in the Kubernetes environment.
