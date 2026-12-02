"""Verify systemd dbus.socket installation for dbus-broker."""

from __future__ import annotations

import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]


class SystemDbusSocketTests(unittest.TestCase):
    def test_dbus_socket_unit_defines_system_bus_socket(self) -> None:
        unit = (REPOSITORY / "systemd/dbus.socket").read_text(encoding="utf-8")

        self.assertIn("ListenStream=/run/dbus/system_bus_socket", unit)
        self.assertIn("WantedBy=sockets.target", unit)

    def test_dbus_broker_installs_and_enables_dbus_socket(self) -> None:
        recipe = (REPOSITORY / "arkanas/01_base.mk").read_text(encoding="utf-8")
        self.assertIn(
            "dbus-broker: download-dbus-broker .dbus-broker-done install-dbus-broker-socket",
            recipe,
        )

        with tempfile.TemporaryDirectory(prefix="arkana-dbus-socket-") as temp_dir:
            work = Path(temp_dir)
            shutil.copytree(REPOSITORY / "arkanas", work / "arkanas")
            shutil.copytree(REPOSITORY / "systemd", work / "systemd")
            shutil.copy2(REPOSITORY / ".buildnum", work / ".buildnum")

            result = subprocess.run(
                [
                    "make",
                    "--no-print-directory",
                    "-f",
                    "arkanas/01_base.mk",
                    "install-dbus-broker-socket",
                ],
                check=False,
                cwd=work,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

            installed = work / "staging/usr/lib/systemd/system/dbus.socket"
            wanted = work / "staging/etc/systemd/system/sockets.target.wants/dbus.socket"
            self.assertTrue(installed.is_file())
            self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o644)
            self.assertEqual(
                installed.read_text(encoding="utf-8"),
                (REPOSITORY / "systemd/dbus.socket").read_text(encoding="utf-8"),
            )
            self.assertTrue(wanted.is_symlink())
            self.assertEqual(
                wanted.readlink(), Path("/usr/lib/systemd/system/dbus.socket")
            )


if __name__ == "__main__":
    unittest.main()
