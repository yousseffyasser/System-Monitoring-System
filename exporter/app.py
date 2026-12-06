# This script defines the Prometheus gauges, 
# calls the collector functions in a loop, sets the gauge values,
# and starts the HTTP server on port 8000.
from flask import Flask, Response
from prometheus_client import Counter, Gauge, generate_latest, start_http_server, Info
import os
import collectors

# Initialize once the first call doesn't return 0.0
collectors.get_total_cpu_percent()
collectors.get_cpu_percpu_percent()

mem_used_gauge = Gauge("system_memory_used_bytes", "Used memory in bytes")
mem_total_gauge = Gauge("system_memory_total_bytes", "Total memory in bytes")
procs_gauge = Gauge("system_process_count", "Number of running processes")
total_cpu_gauge = Gauge('system_total_cpu_percent', 'Total system CPU usage percentage')
cpu_core_percent_gauge = Gauge("system_cpu_core_percent", "CPU usage per core", ['core'])  
uptime_gauge = Gauge("system_uptime_seconds", "Device's uptime")
load_average_gauge = Gauge("system_load_average", "Load average", ['period'])
kernel_info = Info("system_kernel", "Kernel version")
battery_percent_gauge = Gauge(
    "system_battery_percent", "Battery charge percentage", ["battery"]
)
battery_plugged_gauge = Gauge(
    "system_battery_plugged", "Whether the battery is plugged in", ["battery"]
)
disk_percent_gauge = Gauge('system_disk_usage_percent', 'Disk usage percentage per drive', ['mountpoint'])
disk_free_gauge = Gauge('system_disk_free_bytes', 'Free disk space in bytes', ['mountpoint'])
socket_collection_success = Gauge(
    "system_sockets_collection_success",
    "Whether socket metrics were collected successfully (1=yes, 0=no)",
)
socket_gauge = Gauge('system_sockets_count', 'Number of active network sockets', ['protocol'])
disk_read_bytes_total = Counter(
    "system_disk_read_bytes_total", "Cumulative bytes read from each disk", ["disk"]
)
disk_write_bytes_total = Counter(
    "system_disk_write_bytes_total", "Cumulative bytes written to each disk", ["disk"]
)
network_bytes_received_total = Counter(
    "system_network_bytes_received_total",
    "Cumulative bytes received by each network interface",
    ["interface"],
)
network_bytes_sent_total = Counter(
    "system_network_bytes_sent_total",
    "Cumulative bytes sent by each network interface",
    ["interface"],
)

_last_disk_io: dict[str, tuple[int, int]] = {}
_last_network_io: dict[str, tuple[int, int]] = {}


def update():
    # Memory usage
    mem_used_gauge.set(collectors.memory_used_bytes())
    mem_total_gauge.set(collectors.memory_total_bytes())

    # Number of processes running
    procs_gauge.set(collectors.process_count())

    # Total CPU percentage
    total_cpu_gauge.set(collectors.get_total_cpu_percent())

    # Per CPU core percentage
    for core_name, val in collectors.get_cpu_percpu_percent():
        cpu_core_percent_gauge.labels(core=core_name).set(val)

    # Uptime
    uptime_gauge.set(collectors.uptime())

    # Load Average
    load_1m, load_5m, load_15m = collectors.load_average()
    load_average_gauge.labels(period='1m').set(load_1m)
    load_average_gauge.labels(period='5m').set(load_5m)
    load_average_gauge.labels(period='15m').set(load_15m)

    # Kernel Version
    kernel_info.info({"version": collectors.kernel_version()})

    # Battery Info
    info = collectors.battery_info()
    if info is None:
        battery_percent_gauge.remove("system")
        battery_plugged_gauge.remove("system")
    else:
        battery_percent_gauge.labels(battery="system").set(info['percent'])
        battery_plugged_gauge.labels(battery="system").set(info['plugged'])

    # Disk Usage
    for drive in collectors.disk_usage():
        mount = drive['mountpoint']
        
        # Update metrics labeled by the specific drive mountpoint
        disk_percent_gauge.labels(mountpoint=mount).set(drive['percent'])
        disk_free_gauge.labels(mountpoint=mount).set(drive['free'])

    # Disk I/O counters: increment Prometheus counters by the change since
    # the previous scrape.
    for drive in collectors.disk_io_counters():
        disk = str(drive["disk"])
        read_bytes = int(drive["read_bytes"])
        write_bytes = int(drive["write_bytes"])
        previous_read, previous_write = _last_disk_io.get(disk, (0, 0))
        disk_read_bytes_total.labels(disk=disk).inc(max(0, read_bytes - previous_read))
        disk_write_bytes_total.labels(disk=disk).inc(max(0, write_bytes - previous_write))
        _last_disk_io[disk] = (read_bytes, write_bytes)

    # Network I/O counters: increment by per-interface byte deltas.
    for nic in collectors.network_io_counters():
        interface = str(nic["interface"])
        bytes_received = int(nic["bytes_received"])
        bytes_sent = int(nic["bytes_sent"])
        previous_received, previous_sent = _last_network_io.get(interface, (0, 0))
        network_bytes_received_total.labels(interface=interface).inc(
            max(0, bytes_received - previous_received)
        )
        network_bytes_sent_total.labels(interface=interface).inc(
            max(0, bytes_sent - previous_sent)
        )
        _last_network_io[interface] = (bytes_received, bytes_sent)

    # Sockets
    sock_data = collectors.sockets()
    socket_collection_success.set(sock_data["success"])
    if sock_data["success"]:
        socket_gauge.labels(protocol="total").set(sock_data["total"])
        socket_gauge.labels(protocol="tcp").set(sock_data["tcp"])
        socket_gauge.labels(protocol="udp").set(sock_data["udp"])

    

app = Flask(__name__)

@app.route("/")
def home():
    return "Exporter is running!"
@app.route("/metrics")
def metrics():
    update()
    return Response(generate_latest(), 200, {'Content-Type': 'text/plain; charset=utf-8'})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("EXPORTER_PORT", "8000")))
