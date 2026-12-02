import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_group_database():
    records = {}
    group_ids = set()
    for line in (ROOT / "group").read_text(encoding="utf-8").splitlines():
        name, _password, gid, _members = line.split(":", 3)
        if name in records:
            raise AssertionError(f"duplicate group name: {name}")
        if gid in group_ids:
            raise AssertionError(f"duplicate group ID: {gid}")
        records[name] = int(gid)
        group_ids.add(gid)
    return records


class SystemAccountDatabaseTests(unittest.TestCase):
    def test_udev_device_groups_exist(self):
        groups = read_group_database()
        self.assertTrue({"cdrom", "dialout", "tape"}.issubset(groups))

    def test_uuidd_account_has_a_matching_private_group(self):
        groups = read_group_database()
        users = {}
        for line in (ROOT / "passwd").read_text(encoding="utf-8").splitlines():
            name, _password, uid, gid, _gecos, _home, _shell = line.split(":", 6)
            users[name] = (int(uid), int(gid))

        self.assertIn("uuidd", users)
        self.assertEqual(users["uuidd"][0], groups["uuidd"])
        self.assertEqual(users["uuidd"][1], groups["uuidd"])

    def test_uuidd_has_a_locked_shadow_entry(self):
        shadow_entries = {}
        for line in (ROOT / "shadow").read_text(encoding="utf-8").splitlines():
            fields = line.split(":")
            self.assertEqual(len(fields), 9, f"invalid shadow record: {fields[0]}")
            shadow_entries[fields[0]] = fields

        self.assertIn("uuidd", shadow_entries)
        self.assertTrue(shadow_entries["uuidd"][1].startswith("!"))

    def test_pam_stack_drops_modules_not_built_in_the_image(self):
        recipe = (ROOT / "arkanas/01_base.mk").read_text(encoding="utf-8")
        self.assertIn("/pam_selinux\\.so/d", recipe)
        self.assertIn("/pam_console\\.so/d", recipe)

    def test_pam_build_stamp_tracks_its_recipe_and_account_sources(self):
        recipe = (ROOT / "arkanas/01_base.mk").read_text(encoding="utf-8")
        self.assertIn(
            ".linux-pam-done: $(CURDIR)/arkanas/01_base.mk "
            "$(CURDIR)/passwd $(CURDIR)/shadow $(CURDIR)/group",
            recipe,
        )

    def test_shadow_re_sanitizes_pam_stack_after_installing(self):
        recipe = (ROOT / "arkanas/01_base.mk").read_text(encoding="utf-8")
        self.assertIn(
            "shadow: linux-pam download-shadow .shadow-done .shadow-pam-stack-done",
            recipe,
        )

    def test_install_pam_stack_sanitizes_shadow_overwritten_pam_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            (tmp_root / "arkanas").mkdir()
            for rel in (
                "arkanas/01_base.mk",
                "arkanas/staging-guard.mk",
                ".buildnum",
                "passwd",
                "shadow",
                "group",
            ):
                shutil.copy2(ROOT / rel, tmp_root / rel)

            staging = tmp_root / "staging"
            pam_dir = staging / "etc/pam.d"
            pam_dir.mkdir(parents=True)
            (staging / "etc/passwd").write_text("root:x:0:0::/root:/bin/bash\n")
            (staging / "etc/group").write_text("root:x:0:\n")
            (staging / "etc/shadow").write_text("root:!:0:0:99999:7:::\n")
            os.chmod(staging / "etc/passwd", 0o600)
            os.chmod(staging / "etc/group", 0o600)
            os.chmod(staging / "etc/shadow", 0o644)

            (pam_dir / "login").write_text(
                "auth required pam_unix.so\n"
                "session required pam_selinux.so close\n"
                "session optional pam_console.so\n",
                encoding="utf-8",
            )
            (pam_dir / "su").write_text(
                "auth sufficient pam_rootok.so\n"
                "session optional pam_selinux.so open\n",
                encoding="utf-8",
            )

            env = {k: v for k, v in os.environ.items() if k != "STAGING_PATH"}
            for _ in range(2):
                subprocess.run(
                    [
                        "make",
                        "--no-print-directory",
                        "-f",
                        "arkanas/01_base.mk",
                        "install-pam-stack",
                    ],
                    cwd=tmp_root,
                    env=env,
                    check=True,
                )

            login_pam = (pam_dir / "login").read_text(encoding="utf-8")
            su_pam = (pam_dir / "su").read_text(encoding="utf-8")
            self.assertNotIn("pam_selinux.so", login_pam)
            self.assertNotIn("pam_console.so", login_pam)
            self.assertNotIn("pam_selinux.so", su_pam)
            self.assertEqual(login_pam.count("session optional pam_systemd.so"), 1)
            self.assertEqual((staging / "etc/passwd").stat().st_mode & 0o777, 0o644)
            self.assertEqual((staging / "etc/group").stat().st_mode & 0o777, 0o644)
            self.assertEqual((staging / "etc/shadow").stat().st_mode & 0o777, 0o640)


if __name__ == "__main__":
    unittest.main()
