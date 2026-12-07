import unittest
import socket
from types import SimpleNamespace
from unittest.mock import call, patch

from exporter import collectors


class DiskUsageTests(unittest.TestCase):
    def test_returns_usage_once_per_device(self):
        partitions = [
            SimpleNamespace(device="disk-a", mountpoint="/mnt/a", opts="rw", fstype="ext4"),
            SimpleNamespace(device="disk-a", mountpoint="/mnt/a-alias", opts="rw", fstype="ext4"),
            SimpleNamespace(device="disk-b", mountpoint="/mnt/b", opts="rw", fstype="ext4"),
        ]
        usage_a = SimpleNamespace(total=1000, used=400, free=600, percent=40.0)
        usage_b = SimpleNamespace(total=2000, used=500, free=1500, percent=25.0)

        with (
            patch.object(collectors.psutil, "disk_partitions", return_value=partitions),
            patch.object(collectors.os.path, "isdir", return_value=True),
            patch.object(
                collectors.psutil,
                "disk_usage",
                side_effect=[usage_a, usage_b],
            ) as disk_usage,
        ):
            result = collectors.disk_usage()

        self.assertEqual(
            result,
            [
                {
                    "device": "disk-a",
                    "mountpoint": "/mnt/a",
                    "total": 1000,
                    "used": 400,
                    "free": 600,
                    "percent": 40.0,
                },
                {
                    "device": "disk-b",
                    "mountpoint": "/mnt/b",
                    "total": 2000,
                    "used": 500,
                    "free": 1500,
                    "percent": 25.0,
                },
            ],
        )
        self.assertEqual(
            disk_usage.call_args_list,
            [call("/mnt/a"), call("/mnt/b")],
        )

    def test_skips_non_directories_and_unavailable_mounts(self):
        partitions = [
            SimpleNamespace(device="disk-file", mountpoint="/not-a-directory", opts="rw", fstype="ext4"),
            SimpleNamespace(device="disk-permission", mountpoint="/permission-denied", opts="rw", fstype="ext4"),
            SimpleNamespace(device="disk-oserror", mountpoint="/unavailable", opts="rw", fstype="ext4"),
            SimpleNamespace(device="disk-good", mountpoint="/available", opts="rw", fstype="ext4"),
        ]
        valid_usage = SimpleNamespace(total=500, used=125, free=375, percent=25.0)

        with (
            patch.object(collectors.psutil, "disk_partitions", return_value=partitions),
            patch.object(
                collectors.os.path,
                "isdir",
                side_effect=[False, True, True, True],
            ),
            patch.object(
                collectors.psutil,
                "disk_usage",
                side_effect=[PermissionError("denied"), OSError("unavailable"), valid_usage],
            ) as disk_usage,
        ):
            result = collectors.disk_usage()

        self.assertEqual(
            result,
            [
                {
                    "device": "disk-good",
                    "mountpoint": "/available",
                    "total": 500,
                    "used": 125,
                    "free": 375,
                    "percent": 25.0,
                }
            ],
        )
        self.assertEqual(
            disk_usage.call_args_list,
            [
                call("/permission-denied"),
                call("/unavailable"),
                call("/available"),
            ],
        )

    def test_skips_read_only_and_image_filesystems(self):
        partitions = [
            SimpleNamespace(
                device="snap-image",
                mountpoint="/snap/app",
                opts="ro,nodev,relatime",
                fstype="squashfs",
            ),
            SimpleNamespace(
                device="iso-image",
                mountpoint="/media/image",
                opts="rw,relatime",
                fstype="iso9660",
            ),
            SimpleNamespace(
                device="disk-good",
                mountpoint="/data",
                opts="rw,relatime",
                fstype="ext4",
            ),
        ]
        valid_usage = SimpleNamespace(total=1000, used=300, free=700, percent=30.0)

        with (
            patch.object(collectors.psutil, "disk_partitions", return_value=partitions),
            patch.object(collectors.os.path, "isdir", return_value=True) as isdir,
            patch.object(collectors.psutil, "disk_usage", return_value=valid_usage) as disk_usage,
        ):
            result = collectors.disk_usage()

        self.assertEqual([drive["mountpoint"] for drive in result], ["/data"])
        isdir.assert_called_once_with("/data")
        disk_usage.assert_called_once_with("/data")


class BasicCollectorTests(unittest.TestCase):
    def test_memory_used_bytes_returns_used_memory(self):
        with patch.object(
            collectors.psutil,
            "virtual_memory",
            return_value=SimpleNamespace(used=12345),
        ):
            self.assertEqual(collectors.memory_used_bytes(), 12345)

    def test_memory_total_bytes_returns_total_memory(self):
        with patch.object(
            collectors.psutil,
            "virtual_memory",
            return_value=SimpleNamespace(total=98765),
        ):
            self.assertEqual(collectors.memory_total_bytes(), 98765)

    def test_load_average_returns_system_values(self):
        expected = (0.5, 0.4, 0.3)
        with patch.object(collectors.psutil, "getloadavg", return_value=expected):
            self.assertEqual(collectors.load_average(), expected)

    def test_process_count_returns_number_of_process_ids(self):
        with patch.object(collectors.psutil, "pids", return_value=[10, 20, 30]):
            self.assertEqual(collectors.process_count(), 3)

    # def test_get_total_cpu_percent_requests_total_sample(self):
    #     with patch.object(collectors.psutil, "cpu_percent", return_value=27.5) as cpu:
    #         self.assertEqual(collectors.get_total_cpu_percent(), 27.5)
    #     cpu.assert_called_once_with(interval=None, percpu=False)

    # def test_get_cpu_percpu_percent_names_each_core(self):
    #     with patch.object(
    #         collectors.psutil,
    #         "cpu_percent",
    #         return_value=[10.0, 22.5, 0.0],
    #     ) as cpu:
    #         result = collectors.get_cpu_percpu_percent()

    #     self.assertEqual(result, [("cpu0", 10.0), ("cpu1", 22.5), ("cpu2", 0.0)])
    #     cpu.assert_called_once_with(interval=None, percpu=True)

    def test_cpu_getters_return_latest_sample(self):
        with patch.object(collectors, "_latest_cpu_percpu", [10.0, 20.0, 30.0]):
            self.assertEqual(collectors.get_total_cpu_percent(), 20.0)
            self.assertEqual(
                collectors.get_cpu_percpu_percent(),
                [("cpu0", 10.0), ("cpu1", 20.0), ("cpu2", 30.0)],
            )

    def test_cpu_getters_return_zero_before_first_sample(self):
        with patch.object(collectors, "_latest_cpu_percpu", []):
            self.assertEqual(collectors.get_total_cpu_percent(), 0.0)
            self.assertEqual(collectors.get_cpu_percpu_percent(), [])

    def test_uptime_is_current_time_minus_boot_time(self):
        with (
            patch.object(collectors.time, "time", return_value=10000.0),
            patch.object(collectors.psutil, "boot_time", return_value=7600.0),
        ):
            self.assertEqual(collectors.uptime(), 2400.0)

    def test_kernel_version_returns_platform_release(self):
        with patch.object(collectors.platform, "release", return_value="test-kernel"):
            self.assertEqual(collectors.kernel_version(), "test-kernel")


class BatteryInfoTests(unittest.TestCase):
    def test_returns_none_when_no_battery_is_available(self):
        with patch.object(collectors.psutil, "sensors_battery", return_value=None):
            self.assertIsNone(collectors.battery_info())

    def test_returns_float_charge_and_plugged_state(self):
        battery = SimpleNamespace(percent=75, power_plugged=True)
        with patch.object(collectors.psutil, "sensors_battery", return_value=battery):
            self.assertEqual(
                collectors.battery_info(),
                {"percent": 75.0, "plugged": 1.0},
            )

    def test_reports_unplugged_battery(self):
        battery = SimpleNamespace(percent=42.5, power_plugged=False)
        with patch.object(collectors.psutil, "sensors_battery", return_value=battery):
            self.assertEqual(
                collectors.battery_info(),
                {"percent": 42.5, "plugged": 0.0},
            )


class DiskIoCounterTests(unittest.TestCase):
    def test_returns_read_and_write_bytes_per_disk(self):
        counters = {
            "disk-a": SimpleNamespace(read_bytes=123, write_bytes=456),
            "disk-b": SimpleNamespace(read_bytes=789, write_bytes=101),
        }
        with patch.object(
            collectors.psutil,
            "disk_io_counters",
            return_value=counters,
        ) as disk_io:
            result = collectors.disk_io_counters()

        self.assertEqual(
            result,
            [
                {"disk": "disk-a", "read_bytes": 123, "write_bytes": 456},
                {"disk": "disk-b", "read_bytes": 789, "write_bytes": 101},
            ],
        )
        disk_io.assert_called_once_with(perdisk=True, nowrap=True)

    def test_returns_empty_list_when_no_disk_counters_are_available(self):
        with patch.object(collectors.psutil, "disk_io_counters", return_value=None):
            self.assertEqual(collectors.disk_io_counters(), [])

    def test_returns_empty_list_when_disk_io_is_unavailable(self):
        for error in (OSError("unavailable"), NotImplementedError("unsupported")):
            with self.subTest(error=error):
                with patch.object(
                    collectors.psutil,
                    "disk_io_counters",
                    side_effect=error,
                ):
                    self.assertEqual(collectors.disk_io_counters(), [])


class NetworkIoCounterTests(unittest.TestCase):
    def test_returns_received_and_sent_bytes_per_interface(self):
        counters = {
            "eth0": SimpleNamespace(bytes_recv=1234, bytes_sent=5678),
            "lo": SimpleNamespace(bytes_recv=90, bytes_sent=12),
        }
        with patch.object(
            collectors.psutil,
            "net_io_counters",
            return_value=counters,
        ) as network_io:
            result = collectors.network_io_counters()

        self.assertEqual(
            result,
            [
                {"interface": "eth0", "bytes_received": 1234, "bytes_sent": 5678},
                {"interface": "lo", "bytes_received": 90, "bytes_sent": 12},
            ],
        )
        network_io.assert_called_once_with(pernic=True, nowrap=True)

    def test_returns_empty_list_when_network_io_is_unavailable(self):
        with patch.object(collectors.psutil, "net_io_counters", return_value=None):
            self.assertEqual(collectors.network_io_counters(), [])

    def test_returns_empty_list_when_network_io_is_unsupported(self):
        with patch.object(
            collectors.psutil,
            "net_io_counters",
            side_effect=NotImplementedError,
        ):
            self.assertEqual(collectors.network_io_counters(), [])

    def test_returns_empty_list_when_network_io_raises_oserror(self):
        with patch.object(
            collectors.psutil,
            "net_io_counters",
            side_effect=OSError("unavailable"),
        ):
            self.assertEqual(collectors.network_io_counters(), [])


class SocketCollectorTests(unittest.TestCase):
    def test_counts_tcp_and_udp_connections(self):
        connections = [
            SimpleNamespace(type=socket.SOCK_STREAM),
            SimpleNamespace(type=socket.SOCK_STREAM),
            SimpleNamespace(type=socket.SOCK_DGRAM),
        ]
        with patch.object(
            collectors.psutil,
            "net_connections",
            return_value=connections,
        ) as net_connections:
            result = collectors.sockets()

        self.assertEqual(
            result,
            {"success": 1, "total": 3, "tcp": 2, "udp": 1},
        )
        net_connections.assert_called_once_with(kind="inet")

    def test_reports_access_denied_without_raising(self):
        with patch.object(
            collectors.psutil,
            "net_connections",
            side_effect=collectors.psutil.AccessDenied(pid=123),
        ):
            result = collectors.sockets()

        self.assertEqual(result["success"], 0)
        self.assertIn("Could not retrieve network connections", result["error"])


if __name__ == "__main__":
    unittest.main()
