# TUVPYNHW Helm Chart

Helm chart for deploying the two-tier web application (Nginx frontend, Python Flask backend, HPA, and Python load generator).

## Usage

```bash
helm upgrade --install webapp ./helm/webapp --namespace tuvpyn --create-namespace
```
