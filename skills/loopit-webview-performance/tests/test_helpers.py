import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("probe", Path(__file__).parents[1] / "scripts/android_probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class ProbeTests(unittest.TestCase):
    def test_socket_belongs_to_exact_package_pid(self):
        def fake_adb(serial, *args):
            text = ""
            if args[:2] == ("shell", "ps"):
                text = ("PID PPID UID NAME ARGS\n"
                        "120 1 1000 com.example.game com.example.game\n"
                        "121 120 1000 com.example.game:remote com.example.game:remote\n"
                        "130 1 1001 com.example.gameother com.example.gameother\n")
            if args == ("shell", "cat", "/proc/net/unix"):
                text = "\n".join("@" + s for s in ["webview_devtools_remote_120", "webview_devtools_remote_121",
                    "webview_devtools_remote_130", "chrome_devtools_remote", "custom_devtools_remote_120"])
            return {"ok": True, "stdout": text, "stderr": "", "returncode": 0}
        with patch.object(probe, "adb", fake_adb):
            result = probe.probe("fake-device", "com.example.game")
        self.assertEqual(result["owned_socket_candidates"], ["webview_devtools_remote_120", "webview_devtools_remote_121"])
        self.assertEqual(len(result["sockets"]), 5)

    def test_permissions_do_not_look_like_zero_processes_with_full_coverage(self):
        with patch.object(probe, "adb", return_value={"ok": False, "stderr": "permission denied", "returncode": 1}):
            result = probe.probe("fake-device", "com.example.game")
        self.assertFalse(result["receipts"]["processes"]["ok"])
        self.assertEqual(result["owned_socket_candidates"], [])

    def test_config_rejects_unbounded_or_injected_targets(self):
        for package, seconds in [("com.example.game", 0), ("com.example.game", 61), ('x"; reboot', 15)]:
            with self.assertRaises(ValueError):
                probe.config(package, seconds)
        self.assertNotIn('name: "linux.perf"', probe.config("com.example.game", 15))
        self.assertIn('name: "linux.perf"', probe.config("com.example.game", 15, ["com.example.game"]))


if __name__ == "__main__":
    unittest.main()
