import unittest
from pathlib import Path
from xml.etree import ElementTree
from unittest.mock import patch

from twinfi_cli import manage


class DesktopHelperTests(unittest.TestCase):
    def test_allows_desktop_operations(self):
        for argv in (
            ["start"],
            ["start", "--allow-disconnect"],
            ["stop"],
            ["restart"],
            ["enable"],
            ["disable"],
            ["config", "--expect-profile", "guest", "--password-stdin"],
            ["config", "--set", "ssid=Office=Guest", "--set", "band=a", "--password-stdin"],
            ["profile", "create", "guest"],
            ["profile", "create", "guest", "--from", "default", "--set", "ssid=Guest"],
            ["profile", "update", "guest", "--password-stdin"],
            ["profile", "delete", "guest"],
            ["profile", "use", "guest"],
            ["clients", "disconnect", "device", "--block"],
            ["clients", "unblock", "device"],
            ["clients", "limit", "device", "100"],
            ["clients", "unlimit", "device"],
        ):
            with self.subTest(argv=argv):
                self.assertTrue(manage.allowed(argv))

    def test_restricted_operations_are_rejected_before_dispatch(self):
        for argv in (
            [],
            ["update"],
            ["upgrade"],
            ["uninstall"],
            ["run"],
            ["start", "--interface", "wlan0"],
            ["profile", "delete", "guest", "--force"],
            ["clients", "list"],
            ["config", "--set", "password=secret"],
            ["config", "--set", "ssid=Guest", "--show-password"],
            ["restart", "--allow-disconnect"],
            ["config", "--expect-profile", "guest", "--show-password"],
            ["config", "--json", "--show-password"],
            ["read-password"],
        ):
            with self.subTest(argv=argv), patch.object(manage.sys, "argv", ["twinfi-manage", "manage", *argv]):
                with patch.object(manage.cli, "main") as main, patch("sys.stderr"):
                    with self.assertRaises(SystemExit) as result:
                        manage.run()
                self.assertEqual(result.exception.code, 2)
                main.assert_not_called()

    def test_password_uses_separate_entry_point(self):
        commands = (
            (["read-password"], ["config", "--json", "--show-password"]),
            (["manage", "stop"], ["stop"]),
        )
        with patch.object(manage.cli, "main", return_value=0) as main, patch.dict(manage.os.environ):
            for argv, expected in commands:
                with self.subTest(argv=argv), patch.object(manage.sys, "argv", ["twinfi-manage", *argv]):
                    with self.assertRaises(SystemExit) as result:
                        manage.run()
                    self.assertEqual(result.exception.code, 0)
                    main.assert_called_with(expected)

    def test_policy_caches_only_management_for_active_sessions(self):
        path = Path(manage.__file__).with_name("data") / "com.github.twinfi.policy"
        actions = ElementTree.parse(path).findall("action")
        mapping = {
            action.findtext("annotate[@key='org.freedesktop.policykit.exec.argv1']"): action for action in actions
        }
        self.assertEqual(set(mapping), {"manage", "read-password"})
        for route, action in mapping.items():
            executable = action.findtext("annotate[@key='org.freedesktop.policykit.exec.path']")
            self.assertEqual(executable, "/usr/bin/twinfi-manage")
            expected = "auth_admin_keep" if route == "manage" else "auth_admin"
            self.assertEqual(action.findtext("defaults/allow_active"), expected)
            self.assertEqual(action.findtext("defaults/allow_inactive"), "auth_admin")
