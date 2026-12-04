"""Network controls shared by Settings and the profile editor."""

from __future__ import annotations

from gi.repository import Adw, Gtk

from .compat import Dialog, EntryField, switch_row
from .helpers import BANDS, METHODS, channel_options, index_of


class NetworkFields:
    def __init__(self, on_password):
        self.ssid = EntryField("Network Name")
        password = Adw.ActionRow(title="Password", activatable=True, tooltip_text="Change Hotspot Password")
        mask = Gtk.Label(label="•••••", valign=Gtk.Align.CENTER)
        mask.add_css_class("dim-label")
        password.add_suffix(mask)
        password.add_suffix(Gtk.Image(icon_name="go-next-symbolic", valign=Gtk.Align.CENTER))
        password.connect("activated", lambda *_: on_password())

        self.band = Adw.ComboRow(title="Preferred Band", subtitle="Choose a band on supported Wi-Fi cards")
        self.band.set_model(Gtk.StringList.new([label for _, label in BANDS]))
        self.channel = Adw.ComboRow(title="Preferred Channel", subtitle="Choose a channel on supported Wi-Fi cards")
        self.channel_model = Gtk.StringList()
        self.channel.set_model(self.channel_model)
        self.channels: list = []
        self._fill_channels()
        self.band.connect("notify::selected", self._fill_channels)

        self.method = Adw.ComboRow(title="Method")
        self.method.set_model(Gtk.StringList.new([label for _, label, _ in METHODS]))
        self.method.connect("notify::selected", self._describe_method)
        self._describe_method()
        self.iface = Adw.ComboRow(title="Wi-Fi Interface")
        self.iface_model = Gtk.StringList.new(["Automatic"])
        self.iface.set_model(self.iface_model)
        hidden_row, self.hidden = switch_row("Hide Hotspot Name", "Hotspot will be hidden from nearby devices’ scans")
        self.rows = (self.ssid.widget, password, self.band, self.channel, self.method, self.iface, hidden_row)

    def band_value(self) -> str:
        index = self.band.get_selected()
        return BANDS[index][0] if index < len(BANDS) else "bg"

    def channel_value(self) -> str:
        index = self.channel.get_selected()
        return self.channels[index][0] if index < len(self.channels) else "auto"

    def method_value(self) -> str:
        index = self.method.get_selected()
        return METHODS[index][0] if index < len(METHODS) else "auto"

    def values(self, interfaces: list[str]) -> dict:
        index = self.iface.get_selected()
        return {
            "ssid": self.ssid.get_text(),
            "band": self.band_value(),
            "channel": self.channel_value(),
            "method": self.method_value(),
            "interface": interfaces[index - 1] if 0 < index <= len(interfaces) else "auto",
            "hidden": "yes" if self.hidden.get_active() else "no",
        }

    def _fill_channels(self, *_) -> None:
        keep = self.channel_value()
        self.channels = channel_options(self.band_value())
        self.channel_model.splice(0, self.channel_model.get_n_items(), [label for _, label in self.channels])
        self.channel.set_selected(index_of(self.channels, keep))

    def _describe_method(self, *_) -> None:
        index = self.method.get_selected()
        self.method.set_subtitle(METHODS[index][2] if index < len(METHODS) else "")


def show_password_dialog(parent, submit) -> None:
    password = EntryField("New Password", password=True)
    confirm = EntryField("Confirm Password", password=True)
    fields = Adw.PreferencesGroup()
    fields.add(password.widget)
    fields.add(confirm.widget)
    content = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL,
        spacing=12,
        margin_top=12,
        margin_bottom=18,
        margin_start=18,
        margin_end=18,
    )
    content.append(fields)
    feedback = Gtk.Label(label="Use 8–63 characters", wrap=True, xalign=0)
    feedback.add_css_class("dim-label")
    content.append(feedback)
    buttons = Gtk.Box(spacing=6, halign=Gtk.Align.END)
    cancel = Gtk.Button(label="Cancel")
    change = Gtk.Button(label="Change", sensitive=False)
    change.add_css_class("suggested-action")
    buttons.append(cancel)
    buttons.append(change)
    content.append(buttons)
    dialog = Dialog(parent, "Change Hotspot Password", content)
    cancel.connect("clicked", lambda *_: dialog.close())

    def update() -> None:
        value = password.get_text()
        valid = 8 <= len(value) <= 63 and all(" " <= char <= "~" for char in value)
        matches = value == confirm.get_text()
        change.set_sensitive(valid and matches)
        feedback.set_label("Passwords do not match" if confirm.get_text() and not matches else "Use 8–63 characters")

    def done(error: str | None) -> None:
        if error is None:
            dialog.close()
        else:
            fields.set_sensitive(True)
            update()
            feedback.set_label(error)

    def apply(*_) -> None:
        fields.set_sensitive(False)
        change.set_sensitive(False)
        submit(password.get_text(), done)

    password.connect_changed(update)
    confirm.connect_changed(update)
    change.connect("clicked", apply)
    dialog.present()
