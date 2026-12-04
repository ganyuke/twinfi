"""The GUI's only way to talk to twinfi: the CLI, with JSON for data.

Keeping the GUI a client of the CLI means one implementation of every
operation and one privilege boundary: privileged calls run
``pkexec /path/to/twinfi-manage <args>`` (covered by the com.github.twinfi.manage
polkit action), never a root shell. Secrets travel over stdin, never argv.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

TWINFI = shutil.which("twinfi") or "/usr/bin/twinfi"


@dataclass
class Result:
    ok: bool
    message: str
    data: dict = field(default_factory=dict)


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def first_error(text: str) -> str:
    for line in strip_ansi(text).splitlines():
        line = line.strip().lstrip("✘⚠ ").strip()
        if line:
            return line[:200]
    return "Unknown error"


def pkexec_failure(returncode: int, stderr: str) -> Optional[str]:
    """Explain failures that come from pkexec itself rather than twinfi."""
    low = stderr.lower()
    if "no authentication agent" in low:
        return "No polkit authentication agent is running. Start one (e.g. polkit-gnome) or use the terminal."
    if returncode == 126:
        return "Authentication cancelled."
    if returncode == 127 and ("not authorized" in low or "authorization" in low or not stderr.strip()):
        return "Not authorized."
    return None


def _run(argv: List[str], stdin: Optional[str] = None, timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        argv,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=timeout,
        env={**os.environ, "NO_COLOR": "1"},
    )


def trusted_helper(filename: str) -> bool:
    path = Path(filename)
    if not path.is_absolute():
        return False
    try:
        target = path.resolve(strict=True)
        if not target.is_file() or not os.access(target, os.X_OK):
            return False
        for component in {path, target, *path.parents, *target.parents}:
            info = component.stat()
            if info.st_uid != 0 or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                return False
    except (OSError, RuntimeError):
        return False
    return True


class TwinfiBackend:
    def __init__(self, twinfi: str = TWINFI):
        self.twinfi = twinfi
        self.manager = str(Path(twinfi).with_name("twinfi-manage"))

    def available(self) -> bool:
        return os.path.isfile(self.twinfi) and os.access(self.twinfi, os.X_OK)

    # ── unprivileged ──────────────────────────────────────────────────────────

    def _json(self, *args: str) -> dict:
        try:
            proc = _run([self.twinfi, *args], timeout=30)
            return json.loads(proc.stdout) if proc.returncode == 0 else {}
        except (OSError, subprocess.SubprocessError, ValueError):
            return {}

    def status(self) -> dict:
        return self._json("status", "--json")

    def detect(self) -> dict:
        return self._json("detect", "--json")

    def text(self, *args: str) -> str:
        try:
            proc = _run([self.twinfi, *args], timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            return str(exc)
        return strip_ansi(proc.stdout + proc.stderr).strip()

    # ── privileged ────────────────────────────────────────────────────────────

    def privileged(self, *args: str, stdin: Optional[str] = None, success: str = "Done.") -> Result:
        return self._authorized("manage", *args, stdin=stdin, success=success)

    def _authorized(self, *args: str, stdin: Optional[str] = None, success: str) -> Result:
        if not trusted_helper(self.manager):
            return Result(False, "Install the matching system Twinfi package with its root-owned hotspot helper.")
        try:
            proc = _run(["pkexec", self.manager, *args], stdin=stdin)
        except FileNotFoundError:
            return Result(False, "pkexec not found; install polkit.")
        except subprocess.TimeoutExpired:
            return Result(False, "The operation timed out.")
        if proc.returncode == 0:
            return Result(True, success, {"stdout": proc.stdout})
        if not proc.stdout:
            reason = pkexec_failure(proc.returncode, proc.stderr)
            if reason:
                return Result(False, reason)
        return Result(False, first_error(proc.stderr or proc.stdout))

    def start(self, allow_disconnect: bool = False) -> Result:
        args = ["start"] + (["--allow-disconnect"] if allow_disconnect else [])
        return self.privileged(*args, success="Hotspot started.")

    def stop(self) -> Result:
        return self.privileged("stop", success="Hotspot stopped.")

    def restart(self) -> Result:
        return self.privileged("restart", success="Hotspot restarted.")

    def secrets(self) -> Result:
        """Active profile settings including the password (asks for authentication)."""
        result = self._authorized("read-password", success="")
        if result.ok:
            try:
                result.data = json.loads(result.data["stdout"])
            except (KeyError, ValueError):
                return Result(False, "Could not read the configuration.")
        return result

    def save_config(
        self,
        ssid: str,
        password: str,
        band: str,
        interface: str,
        hidden: bool = False,
        method: str = "auto",
        channel: str = "auto",
    ) -> Result:
        return self.set_config(
            {
                "ssid": ssid,
                "band": band,
                "interface": interface or "auto",
                "hidden": "yes" if hidden else "no",
                "method": method,
                "channel": channel,
            },
            password=password,
        )

    def set_config(
        self, changes: dict, success: str = "Settings saved.", *, profile: Optional[str] = None, password: str = ""
    ) -> Result:
        """Save settings, sending a changed password through stdin."""
        args = ["config"]
        if profile is not None:
            args += ["--expect-profile", profile]
        for key, value in changes.items():
            args += ["--set", f"{key}={value}"]
        if password:
            args.append("--password-stdin")
        return self.privileged(*args, stdin=password + "\n" if password else None, success=success)

    def use_profile(self, name: str) -> Result:
        return self.privileged("profile", "use", name, success=f"Using profile “{name}”.")

    def profile(self, name: str) -> dict:
        return self._json("profile", "show", name, "--json")

    def create_profile(
        self, name: str, changes: Optional[dict] = None, *, source: Optional[str] = None, password: str = ""
    ) -> Result:
        return self._write_profile("create", name, changes or {}, password, source)

    def update_profile(self, name: str, changes: dict, *, password: str = "") -> Result:
        return self._write_profile("update", name, changes, password)

    def _write_profile(
        self, action: str, name: str, changes: dict, password: str, source: Optional[str] = None
    ) -> Result:
        args = ["profile", action, name]
        if source is not None:
            args += ["--from", source]
        for key, value in changes.items():
            args += ["--set", f"{key}={value}"]
        if password:
            args.append("--password-stdin")
        success = f"Created profile “{name}”." if action == "create" else "Profile updated."
        return self.privileged(*args, stdin=password + "\n" if password else None, success=success)

    def delete_profile(self, name: str) -> Result:
        return self.privileged("profile", "delete", name, success="Profile deleted.")

    def disconnect(self, client: str, block: bool = False) -> Result:
        args = ["clients", "disconnect", client] + (["--block"] if block else [])
        return self.privileged(*args, success="Device blocked." if block else "Device disconnected.")

    def unblock(self, client: str) -> Result:
        return self.privileged("clients", "unblock", client, success="Device unblocked.")

    def limit(self, client: str, kbps: int) -> Result:
        return self.privileged("clients", "limit", client, str(kbps), success="Speed limit applied.")

    def unlimit(self, client: str) -> Result:
        return self.privileged("clients", "unlimit", client, success="Speed limit removed.")

    def set_autostart(self, enabled: bool) -> Result:
        if enabled:
            return self.privileged("enable", success="The hotspot will start automatically.")
        return self.privileged("disable", success="Automatic start turned off.")
