"""Restricted polkit entry point for desktop hotspot management."""

from __future__ import annotations

import os
import sys

from . import cli

SETTINGS = {"ssid", "band", "channel", "method", "interface", "hidden"}


def _allows_settings(args: list[str], *, empty: bool = False) -> bool:
    password = args[-1:] == ["--password-stdin"]
    if password:
        args = args[:-1]
    return (bool(args) or password or empty) and len(args) % 2 == 0 and all(
        flag == "--set" and "=" in setting and setting.partition("=")[0] in SETTINGS
        for flag, setting in zip(args[::2], args[1::2])
    )


def allowed(argv: list[str]) -> bool:
    if not argv:
        return False
    command, *args = argv
    if command in {"stop", "restart", "enable", "disable"}:
        return not args
    if command == "start":
        return args in ([], ["--allow-disconnect"])
    if command == "profile":
        if len(args) < 2 or not args[1] or args[1].startswith("-"):
            return False
        action, _, *options = args
        if action in {"use", "delete"}:
            return not options
        if action == "create" and options[:1] == ["--from"]:
            if len(options) < 2 or not options[1] or options[1].startswith("-"):
                return False
            options = options[2:]
        return action in {"create", "update"} and _allows_settings(options, empty=action == "create")
    if command == "clients":
        if len(args) < 2 or args[1].startswith("-"):
            return False
        action, _, *options = args
        if action == "disconnect":
            return options in ([], ["--block"])
        if action == "limit":
            return len(options) == 1 and options[0].isascii() and options[0].isdigit()
        return action in {"unblock", "unlimit"} and not options
    if command != "config":
        return False
    if args[:1] == ["--expect-profile"]:
        if len(args) < 3 or not args[1] or args[1].startswith("-"):
            return False
        args = args[2:]
    return _allows_settings(args)


def run() -> None:
    args = sys.argv[1:]
    if args == ["read-password"]:
        args = ["config", "--json", "--show-password"]
    elif args[:1] == ["manage"] and allowed(args[1:]):
        args = args[1:]
    else:
        print("Unsupported desktop hotspot operation.", file=sys.stderr)
        raise SystemExit(2)
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/sbin:/usr/local/bin"
    raise SystemExit(cli.main(args))


if __name__ == "__main__":
    run()
