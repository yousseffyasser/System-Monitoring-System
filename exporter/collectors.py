# The collector functions are plain functions that call psutil and return numbers. 
# They know nothing about Prometheus
# TODO: speed test gpu, cpu temp
import os
import time
import psutil
import platform
import socket
import logging
import threading

logger = logging.getLogger(__name__)
READ_ONLY_FILESYSTEMS = {"erofs", "iso9660", "squashfs"}


def memory_used_bytes() -> int:
    return psutil.virtual_memory().used

def memory_total_bytes() -> int:
    return psutil.virtual_memory().total

def load_average() -> tuple[float, float, float]:
    return psutil.getloadavg()

def process_count() -> int:
    return len(psutil.pids())
# def get_total_cpu_percent() -> float:
#     # interval=None takes a non-blocking sample since the last call
#     return psutil.cpu_percent(interval=None, percpu=False)

# def get_cpu_percpu_percent() -> list[tuple[str, float]]:
#     percentages = psutil.cpu_percent(interval=None, percpu=True)
#     # Returns a clean list of pairs like [("cpu0", 12.5), ("cpu1", 8.0), ...]
#     return [(f"cpu{i}", val) for i, val in enumerate(percentages)]

_cpu_lock = threading.Lock()
_latest_cpu_percpu: list[float] = []

def _sample_cpu_forever(interval: float = 1.0) -> None:
    global _latest_cpu_percpu
    while True:
        sample = psutil.cpu_percent(interval=interval, percpu=True)
        with _cpu_lock:
            _latest_cpu_percpu = sample

def start_cpu_sampler(interval: float = 1.0) -> None:
    threading.Thread(target=_sample_cpu_forever, args=(interval,), daemon=True).start()

def get_total_cpu_percent() -> float:
    with _cpu_lock:
        values = list(_latest_cpu_percpu)
    return sum(values) / len(values) if values else 0.0

def get_cpu_percpu_percent() -> list[tuple[str, float]]:
    with _cpu_lock:
        values = list(_latest_cpu_percpu)
    return [(f"cpu{i}", val) for i, val in enumerate(values)]

def uptime() -> float:
    # Returns the total elapsed seconds since the system booted
    return time.time() - psutil.boot_time()

def kernel_version() -> str:
    return platform.release()

def battery_info() -> dict[str, float] | None:
    battery = psutil.sensors_battery()
    if battery is None:
        return None
    
    return {
        "percent": float(battery.percent),
        "plugged": 1.0 if battery.power_plugged else 0.0
    }

def disk_usage() -> list[dict]:
    disk_data = []
    seen_devices = set()
    # psutil.disk_partitions() gets all mounted drives/volumes
    for partition in psutil.disk_partitions():
        mount_options = set((partition.opts or "").lower().split(","))
        filesystem = (partition.fstype or "").lower()
        if (
            partition.device in seen_devices
            or "ro" in mount_options
            or filesystem in READ_ONLY_FILESYSTEMS
            or not os.path.isdir(partition.mountpoint)
        ):
            continue

        try:
            # Get usage statistics for each mount point
            usage = psutil.disk_usage(partition.mountpoint)
            disk_data.append({
                "device": partition.device,
                "mountpoint": partition.mountpoint,
                "total": usage.total,
                "used": usage.used,
                "free": usage.free,
                "percent": usage.percent
           })
            seen_devices.add(partition.device)
        except PermissionError:
            # Ignore mounts that cannot be read due to permissions.
            continue
        except OSError:
            # Ignore other inaccessible or unavailable mounts.
            continue

    return disk_data

def disk_io_counters() -> list[dict[str, int | str]]:
    try:
        counters = psutil.disk_io_counters(perdisk=True, nowrap=True)
    except (OSError, NotImplementedError):
        return []

    if not counters:
        return []

    return [
        {
            "disk": disk,
            "read_bytes": stats.read_bytes,
            "write_bytes": stats.write_bytes,
        }
        for disk, stats in counters.items()
    ]

def network_io_counters() -> list[dict[str, int | str]]:
    try:
        counters = psutil.net_io_counters(pernic=True, nowrap=True)
    except (OSError, NotImplementedError):
        return []

    if not counters:
        return []

    return [
        {
            "interface": interface,
            "bytes_received": stats.bytes_recv,
            "bytes_sent": stats.bytes_sent,
        }
        for interface, stats in counters.items()
    ]

def sockets() -> dict[str, int | str]:
    """Return socket counts and collection status without raising AccessDenied."""
    try:
        conns = psutil.net_connections(kind="inet")
    except psutil.AccessDenied as e:
        logger.warning("Could not retrieve network connections: %s", e)
        return {
            "success": 0,
            "error": f"Could not retrieve network connections: {e}",
        }

    tcp_count = sum(c.type == socket.SOCK_STREAM for c in conns)
    udp_count = sum(c.type == socket.SOCK_DGRAM for c in conns)

    return {
        "success": 1,
        "total": len(conns),
        "tcp": tcp_count,
        "udp": udp_count,
    }

