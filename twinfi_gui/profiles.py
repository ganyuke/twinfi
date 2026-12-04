"""Create and edit saved hotspot profiles."""

from __future__ import annotations

from gi.repository import Adw, Gtk

from .compat import Dialog, EntryField, confirm_delete
from .helpers import BANDS, METHODS, index_of
from .network_fields import NetworkFields, show_password_dialog


class ProfileDialog:
    def __init__(self, window, name: str | None, current: bool, settings: dict, interfaces: list[str], source: str):
        self.window = window
        self.name = name
        self.source = source
        self.current = current
        self.interfaces = list(interfaces)
        if settings.get("interface") and settings["interface"] not in self.interfaces:
            self.interfaces.append(settings["interface"])

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        form = Adw.PreferencesGroup()
        self.profile_name = EntryField("Profile Name") if name is None else None
        if self.profile_name is not None:
            form.add(self.profile_name.widget)
        self.password = ""
        self.fields = NetworkFields(self._change_password)
        self.fields.ssid.set_text(settings.get("ssid") or "")
        self.fields.band.set_selected(index_of(BANDS, settings.get("band")))
        self.fields.channel.set_selected(index_of(self.fields.channels, settings.get("channel")))
        self.fields.method.set_selected(index_of(METHODS, settings.get("method")))
        self.fields.iface_model.splice(1, 0, self.interfaces)
        saved_interface = settings.get("interface")
        self.fields.iface.set_selected(self.interfaces.index(saved_interface) + 1 if saved_interface else 0)
        self.fields.hidden.set_active(bool(settings.get("hidden")))
        for row in self.fields.rows:
            form.add(row)
        form.set_sensitive(not current)
        body.append(form)
        self.initial = self.fields.values(self.interfaces)

        hint = ""
        if name is None:
            hint = "Uses the current profile’s password unless you change it"
        elif current:
            hint = "Edit the current profile in Network"
        self.feedback = Gtk.Label(label=hint, wrap=True, xalign=0)
        self.feedback.add_css_class("dim-label")
        body.append(self.feedback)

        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.dialog.close())
        header.pack_start(cancel)
        self.apply = Gtk.Button(label="Create" if name is None else "Apply")
        self.apply.add_css_class("suggested-action")
        self.apply.connect("clicked", lambda *_: self._save())
        header.pack_end(self.apply)

        self.delete = Gtk.Button(label="Delete Profile", halign=Gtk.Align.CENTER, visible=name is not None)
        self.delete.add_css_class("destructive-action")
        self.delete.add_css_class("pill")
        self.delete.set_sensitive(name not in (None, "default") and not current)
        self.delete.connect("clicked", lambda *_: self._confirm_delete())

        if self.profile_name is not None:
            self.profile_name.connect_changed(self._update)
        self.fields.ssid.connect_changed(self._update)
        for row in (self.fields.band, self.fields.channel, self.fields.method, self.fields.iface):
            row.connect("notify::selected", self._update)
        self.fields.hidden.connect("notify::active", self._update)
        self._update()

        body.set_margin_top(12)
        body.set_margin_bottom(12)
        body.set_margin_start(18)
        body.set_margin_end(18)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        scroll.set_child(body)
        self.delete.set_margin_top(6)
        self.delete.set_margin_bottom(18)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(scroll)
        content.append(self.delete)
        title = "New Profile" if name is None else ("Default" if name == "default" else name)
        self.dialog = Dialog(window, title, content, width=480, height=540, header=header)

    def _change_password(self) -> None:
        def submit(value, done):
            self.password = value
            self.feedback.set_label("Password change ready to apply")
            self._update()
            done(None)

        show_password_dialog(self.dialog.widget, submit)

    def _update(self, *_) -> None:
        settings = self.fields.values(self.interfaces)
        dirty = self.name is None or bool(self.password) or settings != self.initial
        has_name = self.profile_name is None or bool(self.profile_name.get_text().strip())
        valid = has_name and 1 <= len(settings["ssid"].encode("utf-8")) <= 32
        self.apply.set_sensitive(not self.current and valid and dirty)

    def _save(self) -> None:
        if self.window.busy or not self.apply.get_sensitive():
            return
        name = self.profile_name.get_text().strip() if self.profile_name is not None else self.name
        password = self.password
        settings = self.fields.values(self.interfaces)
        changes = {key: value for key, value in settings.items() if self.initial[key] != value}

        def work():
            if self.name is None:
                return self.window.backend.create_profile(name, settings, source=self.source, password=password)
            return self.window.backend.update_profile(name, changes, password=password)

        self.window.run_privileged(work, on_finish=self._finish)

    def _finish(self, result) -> None:
        if result.ok:
            self.dialog.close()
        else:
            self.feedback.set_label(result.message)

    def _confirm_delete(self) -> None:
        if self.window.busy or not self.delete.get_sensitive():
            return
        def remove():
            self.window.run_privileged(lambda: self.window.backend.delete_profile(self.name), on_finish=self._finish)

        confirm_delete(self.dialog.widget, "Delete Profile?", f"Delete “{self.name}” and its saved settings?", remove)

    def present(self) -> None:
        self.dialog.present()
