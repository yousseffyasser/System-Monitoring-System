# System Monitoring

Prometheus, Grafana, and the main Python exporter run in Docker. The main
exporter supplies the existing system panels. A second copy of the exporter
runs on the monitored host on port 8001; Prometheus keeps its disk capacity,
disk I/O, and network traffic metrics, while the other panels keep their
original data source.

## Run the host system exporter

Use the existing `system_monitoring_venv` environment from the repository root.
If setting up a fresh checkout, create that environment and install the
exporter dependencies once.

On Windows:

```powershell
py -3 -m venv system_monitoring_venv
.\system_monitoring_venv\Scripts\python -m pip install -r exporter/requirements.txt
```

On Linux or macOS:

```sh
python3 -m venv system_monitoring_venv
system_monitoring_venv/bin/python -m pip install -r exporter/requirements.txt
```

Start the host exporter from the repository root on port 8001.

On Windows:

```powershell
$env:EXPORTER_PORT = "8001"
.\system_monitoring_venv\Scripts\python exporter\app.py
```

On Linux or macOS:

```sh
EXPORTER_PORT=8001 system_monitoring_venv/bin/python exporter/app.py
```

Keep it running while monitoring. The host firewall must allow Prometheus in
Docker to connect to port 8001. For unattended use, configure the command to
run as a background service using the host operating system's service manager.

## Run Prometheus and Grafana

Set `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD`, then start the containers:

```sh
docker compose up -d
```

Prometheus scrapes the main exporter in Compose and the host system exporter at
`host.docker.internal:8001`. Docker Desktop provides this host address on
macOS and Windows; Compose also configures the `host-gateway` mapping used by
Docker Engine on Linux. If Prometheus runs on a different machine, change the
`host-system` target in `prometheus/prometheus.yml` to the monitored host's DNS
name or IP address.

Open Grafana at <http://localhost:3000> and Prometheus at
<http://localhost:9090>.
