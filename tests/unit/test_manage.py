import unittest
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
            ["config", "--json", "--show-password"],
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
        ):
            with self.subTest(argv=argv), patch.object(manage.sys, "argv", ["twinfi-manage", *argv]):
                with patch.object(manage.cli, "main") as main, patch("sys.stderr"):
                    with self.assertRaises(SystemExit) as result:
                        manage.run()
                self.assertEqual(result.exception.code, 2)
                main.assert_not_called()
