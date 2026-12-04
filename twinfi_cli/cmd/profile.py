"""profile: named sets of hotspot settings."""

from __future__ import annotations

import json

from .. import state
from ..config import model, store, validate
from ..core import lock, output
from ..core.errors import UsageError
from ..core.output import C
from ..services import hotspot
from .config import parse_assignment, read_password_stdin, show_profile


def _profile_settings(args) -> dict:
    changes = {}
    for item in args.set or []:
        key, value = parse_assignment(item)
        if key in {"active_profile", "password"}:
            raise UsageError(f"{key} cannot be set here.")
        changes[key] = validate.profile_value(key, value)
    if args.password_stdin:
        changes["password"] = validate.password(read_password_stdin())
    return changes


def cmd_profile(args) -> int:
    action = getattr(args, "action", None) or "list"

    if action == "list":
        config = store.load()
        output.head("twinfi — Profiles")
        output.blank()
        for name in model.profile_names(config):
            marker = f"{C.GREEN}*{C.RESET}" if name == model.active_name(config) else " "
            output.detail(f"{marker} {name}")
        output.blank()
        return 0

    if action == "show":
        config = store.load()
        name = args.name or model.active_name(config)
        if name not in config["profiles"]:
            raise UsageError(f"Profile not found: {name}")
        if args.json:
            settings = {key: value for key, value in config["profiles"][name].items() if key != "password"}
            print(json.dumps({"settings": settings, "current": name == model.active_name(config)}))
            return 0
        output.blank()
        show_profile(name, config["profiles"][name], reveal=False)
        output.blank()
        return 0

    hotspot.require_root("Changing profiles")
    changes = _profile_settings(args) if action in {"create", "update"} else {}
    with lock.command_lock("profile"):
        config = store.load()
        previous = model.active_name(config)
        if action == "use":
            model.use_profile(config, args.name)
            message = f"Active profile: {args.name}"
        elif action == "create":
            model.create_profile(config, args.name, args.from_profile)
            config["profiles"][args.name.strip()].update(changes)
            message = f"Created profile: {args.name.strip()}"
        elif action == "update":
            if args.name not in config["profiles"]:
                raise UsageError(f"Profile not found: {args.name}")
            if args.name == previous:
                raise UsageError("Edit the current profile in Network settings.")
            config["profiles"][args.name].update(changes)
            message = f"Updated profile: {args.name}"
        elif action == "delete":
            model.delete_profile(config, args.name)
            message = f"Deleted profile: {args.name}"
        else:
            raise UsageError(f"Unknown profile action: {action}")
        store.save(config)
        if action == "use" and args.name != previous:
            active = state.load()
            if active is not None and not active.settings_pending:
                active.settings_pending = True
                state.save(active)
    output.ok(message)
    if action == "use" and hotspot.current():
        output.info("Restart the hotspot to apply: sudo twinfi stop && sudo twinfi start")
    return 0
