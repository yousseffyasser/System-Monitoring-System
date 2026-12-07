# System Monitoring Stack

[![CI](https://github.com/yousseffyasser/System-Monitoring-System/actions/workflows/ci.yml/badge.svg)](https://github.com/yousseffyasser/System-Monitoring-System/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11-blue)
![License](https://img.shields.io/badge/license-MIT-green)

A small monitoring stack for a single machine. A Python exporter publishes system
metrics in Prometheus format, Prometheus scrapes them and evaluates alert rules, and
Grafana shows a dashboard that is provisioned from files, so no manual setup in the
UI is needed.

![Dashboard](docs/dashboard/dashboard-3.png)

## Features

- **Python exporter** (`psutil` + `prometheus_client`) exposing system metrics for CPU, memory, disk, network, load, sockets, uptime, kernel version and battery.
- **Docker Compose** setup for the exporter, Prometheus and Grafana, with a healthcheck and a non-root exporter container.
- **Grafana dashboard and datasource provisioned as code** (16 panels).
- **Prometheus alert rules** for exporter downtime and high host CPU, memory and disk usage.
- **Unit tests and CI**: GitHub Actions runs the tests, validates the Grafana JSON, Compose file and Prometheus config/rules (`promtool`), and builds the exporter image on every push.

## Architecture

```
 monitored host                          Docker Compose
┌───────────────────────┐        ┌────────────────────────────────────────┐
│ exporter  :8001       │◄───────┤                                        │
│ (host CPU, memory,    │ scrape │  Prometheus :9090  ──►  Grafana :3000  │
│  disk, network)       │        │   ▲   alert rules        dashboard     │
└───────────────────────┘        │   │ scrape                             │
                                 │  python-exporter :8000 (container)     │
                                 └────────────────────────────────────────┘
```

Two copies of the same exporter run on purpose. A process inside a container sees the
container's (or Docker Desktop VM's) view of the system, so the copy on the host
supplies the real host disk, network and memory metrics, and the containerized copy
supplies the remaining panels.

## Quick start

**Requirements:** Docker with Compose, Git, and Python 3.11+ (for the host exporter).

1. Clone the repository and create your `.env`:
   ```sh
   git clone https://github.com/yousseffyasser/System-Monitoring-System.git
   cd System-Monitoring-System
   cp .env.example .env        # then set a real GRAFANA_ADMIN_PASSWORD
   ```
2. Start the host exporter on port 8001 (keep it running):

   Windows:
   ```powershell
   py -3 -m venv system_monitoring_venv
   .\system_monitoring_venv\Scripts\python -m pip install -r exporter/requirements.txt
   $env:EXPORTER_PORT = "8001"
   .\system_monitoring_venv\Scripts\python exporter\app.py
   ```
   Linux / macOS:
   ```sh
   python3 -m venv system_monitoring_venv
   system_monitoring_venv/bin/python -m pip install -r exporter/requirements.txt
   EXPORTER_PORT=8001 system_monitoring_venv/bin/python exporter/app.py
   ```
3. Start the stack:
   ```sh
   docker compose up -d --build
   ```
4. Open the services:

   | Service | URL |
   |---|---|
   | Grafana (dashboard "System Monitoring Dashboard") | http://localhost:3000 |
   | Prometheus | http://localhost:9090 |
   | Prometheus alerts | http://localhost:9090/alerts |
   | Container exporter metrics | http://localhost:8000/metrics |

The host firewall must allow Prometheus (in Docker) to reach port 8001. Prometheus
reaches the host through `host.docker.internal`, which Docker Desktop provides on
Windows and macOS and Compose maps with `host-gateway` on Linux. If Prometheus runs on
another machine, change the `host-system` target in `prometheus/prometheus.yml`.

## Metrics

All metrics are prefixed with `system_`.

| Metric | Type | Labels | Description |
|---|---|---|---|
| `memory_used_bytes` | gauge | | Used memory |
| `memory_total_bytes` | gauge | | Total memory |
| `process_count` | gauge | | Number of running processes |
| `total_cpu_percent` | gauge | | Total CPU usage |
| `cpu_core_percent` | gauge | `core` | CPU usage per core |
| `uptime_seconds` | gauge | | Time since boot |
| `load_average` | gauge | `period` (1m, 5m, 15m) | Load average |
| `kernel_info` | info | `version` | Kernel version |
| `battery_percent` | gauge | `battery` | Battery charge (only on machines with a battery) |
| `battery_plugged` | gauge | `battery` | 1 if plugged in (only on machines with a battery) |
| `disk_usage_percent` | gauge | `mountpoint` | Disk usage per mount |
| `disk_free_bytes` | gauge | `mountpoint` | Free disk space per mount |
| `disk_read_bytes_total` | counter | `disk` | Cumulative bytes read |
| `disk_write_bytes_total` | counter | `disk` | Cumulative bytes written |
| `network_bytes_received_total` | counter | `interface` | Cumulative bytes received |
| `network_bytes_sent_total` | counter | `interface` | Cumulative bytes sent |
| `sockets_count` | gauge | `protocol` | Open network sockets (tcp, udp, total) |
| `sockets_collection_success` | gauge | | 1 if socket data was collected successfully |

The disk and network throughput panels use `rate()` over the counters.

## Alerts

Defined in `prometheus/alerts.yml` and validated in CI with `promtool check rules`.

| Alert | Condition | For | Severity |
|---|---|---|---|
| `ExporterTargetDown` | a scrape target is down | 2 min | critical |
| `HostCpuUsageHigh` | host CPU above 85% | 5 min | warning |
| `HostMemoryUsageHigh` | host memory above 90% | 5 min | warning |
| `HostDiskUsageHigh` | any disk above 90% | 10 min | warning |

![Alerts firing](docs/alerts_firing/cpu-usage-firing.png)

**How the alerts were verified:** `ExporterTargetDown` was triggered by stopping the exporter, `HostMemoryUsageHigh` fired under the machine's real memory usage, `HostCpuUsageHigh` fired under a synthetic CPU load, and `HostDiskUsageHigh` was verified by temporarily lowering its threshold, since the disk wasn't actually full.

## Tests and CI

Run the unit tests locally from the repository root:

```sh
python -m unittest discover -s tests -v
```

The tests mock `psutil` and cover the collectors (disk usage and read-only mounts, disk
and network counters, sockets, battery and basic metrics). The workflow in
`.github/workflows/ci.yml` runs on every push and pull request: compile check, unit
tests, Grafana JSON validation, `docker compose config`, `promtool` checks for the
Prometheus config and alert rules, and a build of the exporter image.

## Configuration

| Variable | Used by | Description |
|---|---|---|
| `GRAFANA_ADMIN_USER` | Compose | Grafana admin username |
| `GRAFANA_ADMIN_PASSWORD` | Compose | Grafana admin password (set in `.env`, never committed) |
| `EXPORTER_PORT` | exporter | Port the exporter listens on (default `8000`) |

## Project structure

```
exporter/       Python exporter (app.py, collectors.py), Dockerfile, requirements
prometheus/     prometheus.yml and alerts.yml
grafana/        provisioned datasource and dashboard JSON
tests/          unit tests for the collectors
docker-compose.yml, .env.example, .github/workflows/ci.yml
```

## Limitations

- Built for monitoring **one machine**. There is no service discovery, long-term storage or Alertmanager, so alerts are visible in Prometheus but not sent anywhere.
- The exporter runs on Flask's built-in server, and the metrics endpoint has **no authentication**. Do not expose ports 8000, 8001, 9090 or 3000 to untrusted networks.
- CPU usage is sampled in a background thread once per second, so a reading can lag the real value by up to a second.
- Inside a container the exporter reports the container's or VM's view of the system, which is why a second exporter runs on the host.
- Battery metrics exist only on machines with a battery. GPU, SMART status, CPU temperature and speed tests are not collected.

## License

MIT. See [LICENSE](LICENSE).