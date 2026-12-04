"""Settings tab: network settings, profiles, start at boot and login, and the hardware report."""

from __future__ import annotations

from gi.repository import Adw, GLib, Gtk, Pango

from ..compat import OutputDialog, esc, preferences_group_with_action, switch_row
from ..helpers import (
    APP_ID,
    AUTOSTART_INITS,
    BANDS,
    METHODS,
    capability_rows,
    index_of,
    load_gui_prefs,
    login_entry_path,
    save_gui_prefs,
    set_login_start,
)
from ..network_fields import NetworkFields, show_password_dialog
from ..profiles import ProfileDialog


class SettingsPage:
    def __init__(self, window):
        self.window = window
        self._synced: dict = {}
        self._profile = None
        self._save_source = 0
        self._restart_pending = False
        self._ifaces: list = []
        self._updating = False
        self._hw_rows: list = []
        self.widget = Adw.PreferencesPage()

        # ── network ───────────────────────────────────────────────────────────
        self.restart = Gtk.Button(label="Restart Hotspot", valign=Gtk.Align.CENTER, sensitive=False)
        self.restart.add_css_class("suggested-action")
        self.restart.connect("clicked", lambda *_: self.window.run_privileged(self.window.backend.restart))
        self.network = preferences_group_with_action("Network", self.restart)
        self.network.set_sensitive(False)
        self.fields = NetworkFields(self._show_password_dialog)
        self.fields.ssid.connect_commit(self._commit_network_name)
        for row in self.fields.rows:
            self.network.add(row)
        for row in (self.fields.band, self.fields.channel, self.fields.method, self.fields.iface):
            row.connect("notify::selected", self._queue_save)
        self.fields.hidden.connect("notify::active", self._queue_save)
        self.widget.add(self.network)

        # ── profiles ──────────────────────────────────────────────────────────
        self._profile_rows: dict = {}
        add_profile = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Add Profile", valign=Gtk.Align.CENTER)
        add_profile.add_css_class("flat")
        add_profile.connect("clicked", lambda *_: self._open_profile())
        self.profiles = preferences_group_with_action("Profiles", add_profile)
        self.widget.add(self.profiles)

        # ── startup ───────────────────────────────────────────────────────────
        startup = Adw.PreferencesGroup(title="Startup")
        self.autostart_row, self.autostart = switch_row(
            "Start automatically", "Start at boot and recover after sleep and Wi-Fi changes"
        )
        self.autostart.connect("notify::active", self._on_autostart)
        startup.add(self.autostart_row)
        self.login_row, self.login = switch_row(
            "Show in the tray at login", "Open this app in the system tray when you log in"
        )
        self.login.set_active(login_entry_path().exists())
        self.login.connect("notify::active", self._on_login_start)
        startup.add(self.login_row)
        self.tray_hide_row, self.tray_hide = switch_row(
            "Hide tray icon while the hotspot is off",
            "The panel may tuck it away; some, like waybar, hide it completely",
        )
        self.tray_hide.set_active(bool(load_gui_prefs().get("tray_hide_when_off")))
        self.tray_hide.connect("notify::active", self._on_tray_hide)
        startup.add(self.tray_hide_row)
        self.widget.add(startup)

        # ── hardware ──────────────────────────────────────────────────────────
        hardware = Adw.PreferencesGroup(title="Hardware")
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.card.add_css_class("card")
        card_content = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=2,
            margin_top=9,
            margin_bottom=9,
            margin_start=14,
            margin_end=14,
        )
        card_label = Gtk.Label(label="Wi-Fi Card", xalign=0)
        card_label.add_css_class("caption")
        card_label.add_css_class("dim-label")
        self.card_value = Gtk.Label(
            label="Detecting…", xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR
        )
        card_content.append(card_label)
        card_content.append(self.card_value)
        self.card.append(card_content)
        hardware.add(self.card)
        self.widget.add(hardware)

        self.capabilities = Adw.PreferencesGroup(title="Hotspot Checks", visible=False)
        self.widget.add(self.capabilities)

        usb = Adw.PreferencesGroup(title="USB Wi-Fi Adapters")
        for title, command in (("Scan for Adapters", "scan-usb"), ("Find Compatible Adapters", "recommend")):
            row = Adw.ActionRow(title=title, activatable=True)
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic", valign=Gtk.Align.CENTER))
            row.connect("activated", lambda _row, t=title, cmd=command: self._show_usb_results(t, cmd))
            usb.add(row)
        self.widget.add(usb)

    # ── updates ───────────────────────────────────────────────────────────────

    def _sync(self, key, current, value, setter) -> None:
        """Only overwrite a field the user hasn't changed since the last sync."""
        last = self._synced.get(key)
        if last is None or current == last:
            setter(value)
            self._synced[key] = value

    def update(self, data: dict, detect: dict) -> None:
        config = data.get("config") or {}
        profile = config.get("active_profile")
        if profile != self._profile:
            if self._save_source:
                GLib.source_remove(self._save_source)
                self._save_source = 0
            self._synced.clear()
            self._profile = profile
        self._restart_pending = bool((data.get("hotspot") or {}).get("settings_pending"))
        self.update_network_controls()
        self._update_profiles(config.get("profiles") or [], profile)
        if not config:
            return
        self._updating = True
        try:
            self._sync("ssid", self.fields.ssid.get_text(), config.get("ssid") or "", self.fields.ssid.set_text)
            band_index = 1 if config.get("band") == "a" else 0
            self._sync("band", self.fields.band.get_selected(), band_index, self.fields.band.set_selected)
            channel_index = index_of(self.fields.channels, config.get("channel") or "auto")
            self._sync("channel", self.fields.channel.get_selected(), channel_index, self.fields.channel.set_selected)
            method_index = index_of(METHODS, config.get("method") or "auto")
            self._sync("method", self.fields.method.get_selected(), method_index, self.fields.method.set_selected)

            names = [i["name"] for i in data.get("interfaces") or [] if i.get("type") != "AP"]
            if names != self._ifaces:
                self.fields.iface_model.splice(1, self.fields.iface_model.get_n_items() - 1, names)
                self._ifaces = names
            wanted = config.get("interface")
            iface_index = names.index(wanted) + 1 if wanted in names else 0
            self._sync("interface", self.fields.iface.get_selected(), iface_index, self.fields.iface.set_selected)
            self._sync("hidden", self.fields.hidden.get_active(), bool(config.get("hidden")), self.fields.hidden.set_active)

            autostart = data.get("autostart") or {}
            self.autostart_row.set_sensitive(autostart.get("init") in AUTOSTART_INITS)
            self.autostart.set_active(bool(autostart.get("enabled")))
        finally:
            self._updating = False

    def update_hardware(self, detect: dict) -> None:
        for row in self._hw_rows:
            self.capabilities.remove(row)
        self._hw_rows = []
        cap = detect.get("capability") or {}
        self.capabilities.set_visible(bool(cap))
        if not cap:
            self.card_value.set_label("Not detected" if detect else "Detection failed")
            self.card.set_tooltip_text(None)
            return
        self.card_value.set_label(cap.get("chipset") or cap.get("interface") or "Unknown")
        details = [cap.get("interface"), cap.get("driver")]
        self.card.set_tooltip_text(" · ".join(part for part in details if part) or None)
        theme = Gtk.IconTheme.get_for_display(self.widget.get_display())
        for title, subtitle, ok in capability_rows(detect):
            row = Adw.ActionRow(title=esc(title), subtitle=esc(subtitle))
            label = "Available" if ok else "Unavailable"
            state = "available" if ok else "unavailable"
            icon_name = f"{APP_ID}-hardware-{state}-symbolic"
            if theme.has_icon(icon_name):
                status = Gtk.Image(icon_name=icon_name, tooltip_text=label)
            else:
                status = Gtk.Label(label=label)
            status.set_valign(Gtk.Align.CENTER)
            status.add_css_class("success" if ok else "error")
            row.add_prefix(status)
            self.capabilities.add(row)
            self._hw_rows.append(row)

    # ── actions ───────────────────────────────────────────────────────────────

    def update_network_controls(self) -> None:
        self.network.set_sensitive(bool(self._profile) and not self.window.busy)
        self.restart.set_sensitive(self._restart_pending and not self._save_source and not self.window.busy)

    def _commit_network_name(self) -> None:
        if not self.window.busy and self.fields.ssid.get_text() != self._synced.get("ssid"):
            self._queue_save()

    def _queue_save(self, *_) -> None:
        if not self._updating and self._profile and not self._save_source:
            self._save_source = GLib.timeout_add(200, self._save_changes)
            self.update_network_controls()

    def _save_changes(self) -> bool:
        if self.window.busy:
            return True
        self._save_source = 0
        self.update_network_controls()
        iface = self.fields.iface.get_selected()
        channel = self.fields.channel.get_selected()
        method = self.fields.method.get_selected()
        inputs = {
            "ssid": self.fields.ssid.get_text(),
            "band": self.fields.band.get_selected(),
            "channel": channel,
            "method": method,
            "interface": iface,
            "hidden": self.fields.hidden.get_active(),
        }
        values = self.fields.values(self._ifaces)
        changes = {key: values[key] for key, value in inputs.items() if value != self._synced.get(key)}
        if "ssid" in changes and not 1 <= len(changes["ssid"].encode("utf-8")) <= 32:
            self.window.toast("Enter a network name of 1–32 bytes.")
            changes.pop("ssid")
        if changes:
            profile = self._profile

            def refresh_saved_fields(_) -> None:
                for key in changes:
                    self._synced.pop(key, None)

            self.window.run_privileged(
                lambda: self.window.backend.set_config(changes, success="", profile=profile),
                on_finish=refresh_saved_fields,
            )
        return False

    def _show_password_dialog(self) -> None:
        profile = self._profile

        def submit(value, done):
            if self.window.busy:
                done("Wait for the current action to finish.")
                return
            self.window.run_privileged(
                lambda: self.window.backend.set_config({}, success="", profile=profile, password=value),
                on_finish=lambda result: done(None if result.ok else result.message),
            )

        show_password_dialog(self.window, submit)

    def _update_profiles(self, names: list[str], current: str | None) -> None:
        ordered = sorted(names, key=lambda name: (name != "default", name.casefold()))
        if list(self._profile_rows) != ordered:
            for row in self._profile_rows.values():
                self.profiles.remove(row)
            self._profile_rows.clear()
            for name in ordered:
                row = Adw.ActionRow(title="Default" if name == "default" else esc(name))
                gear = Gtk.Button(
                    icon_name="emblem-system-symbolic", tooltip_text="Profile Settings", valign=Gtk.Align.CENTER
                )
                gear.add_css_class("flat")
                gear.connect("clicked", lambda _button, profile=name: self._open_profile(profile))
                row.add_suffix(gear)
                row.connect("activated", lambda _row, profile=name: self._select_profile(profile))
                self.profiles.add(row)
                self._profile_rows[name] = row
        for name, row in self._profile_rows.items():
            row.set_subtitle("Current" if name == current else "")
            row.set_activatable(name != current)

    def _select_profile(self, name: str) -> None:
        if name == self._profile:
            return
        if self._save_source:
            self.window.toast("Wait for the network change to save.")
            return
        self.window.run_privileged(lambda: self.window.backend.use_profile(name))

    def _open_profile(self, name: str | None = None) -> None:
        if not self._profile or self.window.busy:
            return
        source = self._profile
        if name is None:
            ProfileDialog(self.window, None, False, self.window.data["config"], self._ifaces, source).present()
            return

        def loaded(data):
            if "settings" not in data:
                self.window.toast("Could not load the profile.")
                return
            ProfileDialog(self.window, name, data["current"], data["settings"], self._ifaces, source).present()

        self.window.run_async(lambda: self.window.backend.profile(name), loaded)

    def _on_autostart(self, switch, _pspec) -> None:
        if self._updating:
            return
        enabled = switch.get_active()
        self.window.run_privileged(lambda: self.window.backend.set_autostart(enabled))

    def _on_login_start(self, switch, _pspec) -> None:
        try:
            set_login_start(switch.get_active())
        except OSError as exc:
            self.window.toast(f"Could not change the login setting: {exc.strerror or exc}")

    def _on_tray_hide(self, switch, _pspec) -> None:
        hide = switch.get_active()
        try:
            save_gui_prefs({**load_gui_prefs(), "tray_hide_when_off": hide})
        except OSError as exc:
            self.window.toast(f"Could not save the tray setting: {exc.strerror or exc}")
        if self.window.tray is not None:
            self.window.tray.set_hide_when_off(hide)

    def _show_usb_results(self, title: str, command: str) -> None:
        results = OutputDialog(self.window, title, "Scanning…" if command == "scan-usb" else "Loading…")
        results.present()
        self.window.run_async(
            lambda: self.window.backend.text(command),
            lambda text: results.set_text(text or "No results"),
        )
