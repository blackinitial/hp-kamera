#!/usr/bin/env python3
"""HP Kamera — aplikasi panel top bar & jendela kontrol (GTK 3 + AppIndicator)."""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Optional

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")

from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hp_kamera_ctl as ctl  # noqa: E402

SIZE_LABELS = {
    "1280x720": "1280 × 720 (HD)",
    "640x480": "640 × 480 (VGA)",
    "1280x960": "1280 × 960 (4:3)",
    "1920x1080": "1920 × 1080 (Full HD)",
}


def _find_data_file(name: str) -> Optional[Path]:
    here = Path(__file__).resolve().parent
    for candidate in (here / name, here.parent / "data" / name):
        if candidate.is_file():
            return candidate
    return None


def _find_icon_dir() -> Optional[Path]:
    here = Path(__file__).resolve().parent
    for candidate in (here.parent / "data" / "icons", here / "icons"):
        if candidate.is_dir():
            return candidate
    return None


def _load_css() -> None:
    css_path = _find_data_file("style.css")
    if not css_path:
        return
    provider = Gtk.CssProvider()
    try:
        provider.load_from_path(str(css_path))
    except GLib.Error:
        return
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )


class HPKameraApplication(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id=ctl.APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.add_main_option(
            "tray", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
            "Mulai tersembunyi di panel top bar", None,
        )
        self.add_main_option(
            "version", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
            "Tampilkan versi", None,
        )

        self.controller = ctl.BackendController()
        self.status: Optional[dict[str, Any]] = None
        self.view: Optional[dict[str, Any]] = None
        self.busy = False
        self.busy_text = ""
        self._updating = False
        self._refreshing = False
        self._error = ""

        self.window: Optional[Gtk.ApplicationWindow] = None
        self.indicator: Optional[AppIndicator.Indicator] = None
        self.menu: Optional[Gtk.Menu] = None
        self._size_options = list(ctl.SIZES)
        self._cam_items: dict[str, Gtk.RadioMenuItem] = {}
        self._size_items: dict[str, Gtk.RadioMenuItem] = {}
        self._widgets: dict[str, Any] = {}

    # ---------- GApplication ----------

    def do_handle_local_options(self, options: GLib.VariantDict) -> int:
        if options.contains("version"):
            print(f"HP Kamera {ctl.APP_VERSION}")
            return 0
        return -1

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        Gtk.Window.set_default_icon_name("hp-kamera")

        icon_dir = _find_icon_dir()
        if icon_dir is not None:
            theme = Gtk.IconTheme.get_default()
            if theme is not None:
                theme.append_search_path(str(icon_dir))
        _load_css()

        self.hold()
        self._build_indicator()
        self._build_window()

        GLib.timeout_add_seconds(2, self._poll_tick)
        self._refresh_async()

    def do_command_line(self, command_line: Gio.ApplicationCommandLine) -> int:
        options = command_line.get_options_dict()
        tray_only = options.contains("tray")
        if self.window is not None and not tray_only:
            self.show_window()
        return 0

    def _poll_tick(self) -> bool:
        if not self.busy:
            self._refresh_async()
        return True

    # ---------- tray / top bar ----------

    def _build_indicator(self) -> None:
        self.indicator = AppIndicator.Indicator.new(
            "hp-kamera",
            ctl.ICON_OFF,
            AppIndicator.IndicatorCategory.APPLICATION_STATUS,
        )
        self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        self.indicator.set_title("HP Kamera")
        self.indicator.set_icon_full(ctl.ICON_OFF, "HP Kamera")

        menu = Gtk.Menu()

        self.mi_header = Gtk.MenuItem(label="Menunggu HP")
        self.mi_header.set_sensitive(False)
        menu.append(self.mi_header)
        menu.append(Gtk.SeparatorMenuItem())

        self.mi_stream = Gtk.CheckMenuItem(label="Kamera menyala")
        self.mi_stream.connect("toggled", self._on_menu_stream_toggled)
        menu.append(self.mi_stream)

        # Submenu kamera
        cam_menu_item = Gtk.MenuItem(label="Kamera")
        cam_menu = Gtk.Menu()
        cam_menu_item.set_submenu(cam_menu)
        first_cam = None
        for value, label in ctl.CAMERAS:
            if first_cam is None:
                item = Gtk.RadioMenuItem(label=label)
                first_cam = item
            else:
                item = Gtk.RadioMenuItem.new_with_label_from_widget(first_cam, label)
            item.connect("toggled", self._on_menu_camera_toggled, value)
            cam_menu.append(item)
            self._cam_items[value] = item
        menu.append(cam_menu_item)

        # Submenu resolusi
        size_menu_item = Gtk.MenuItem(label="Resolusi")
        size_menu = Gtk.Menu()
        size_menu_item.set_submenu(size_menu)
        first_size = None
        for value in self._size_options:
            label = SIZE_LABELS.get(value, value)
            if first_size is None:
                item = Gtk.RadioMenuItem(label=label)
                first_size = item
            else:
                item = Gtk.RadioMenuItem.new_with_label_from_widget(first_size, label)
            item.connect("toggled", self._on_menu_size_toggled, value)
            size_menu.append(item)
            self._size_items[value] = item
        menu.append(size_menu_item)

        menu.append(Gtk.SeparatorMenuItem())

        self.mi_auto = Gtk.CheckMenuItem(label="Mode otomatis (deteksi HP)")
        self.mi_auto.connect("toggled", self._on_menu_auto_toggled)
        menu.append(self.mi_auto)

        menu.append(Gtk.SeparatorMenuItem())

        item_control = Gtk.MenuItem(label="Panel Kontrol\u2026")
        item_control.connect("activate", lambda *_: self.show_window())
        menu.append(item_control)

        item_refresh = Gtk.MenuItem(label="Muat ulang status")
        item_refresh.connect("activate", lambda *_: self._refresh_async())
        menu.append(item_refresh)

        menu.append(Gtk.SeparatorMenuItem())

        item_quit = Gtk.MenuItem(label="Keluar dari Panel")
        item_quit.connect("activate", lambda *_: self.quit_app())
        menu.append(item_quit)

        menu.show_all()
        self.menu = menu
        self.indicator.set_menu(menu)

    # ---------- jendela utama ----------

    def _build_window(self) -> None:
        win = Gtk.ApplicationWindow(application=self)
        win.set_title("HP Kamera")
        win.set_default_size(500, 620)
        win.set_size_request(440, -1)
        win.set_icon_name("hp-kamera")
        win.get_style_context().add_class("hp-window")
        win.connect("delete-event", self._on_window_delete)

        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title("HP Kamera")
        header.set_subtitle("Kamera eksternal HP Android")
        btn_refresh = Gtk.Button()
        btn_refresh.set_image(
            Gtk.Image.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        )
        btn_refresh.set_tooltip_text("Muat ulang status")
        btn_refresh.connect("clicked", lambda *_: self._refresh_async())
        header.pack_end(btn_refresh)
        win.set_titlebar(header)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.get_style_context().add_class("hp-content")
        win.add(outer)

        # --- Kartu status ---
        status_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        status_card.get_style_context().add_class("hp-card")

        self.status_icon_box = Gtk.Box()
        self.status_icon_box.set_valign(Gtk.Align.CENTER)
        self.status_icon_box.get_style_context().add_class("hp-status-icon")
        self.status_icon_box.get_style_context().add_class("off")
        self.img_status = Gtk.Image.new_from_icon_name(
            ctl.ICON_OFF, Gtk.IconSize.LARGE_TOOLBAR
        )
        self.img_status.set_pixel_size(26)
        self.status_icon_box.add(self.img_status)
        status_card.pack_start(self.status_icon_box, False, False, 0)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        text_box.set_valign(Gtk.Align.CENTER)
        self.lbl_title = Gtk.Label(label="Memuat status\u2026", xalign=0)
        self.lbl_title.get_style_context().add_class("hp-title")
        self.lbl_subtitle = Gtk.Label(xalign=0)
        self.lbl_subtitle.set_line_wrap(True)
        self.lbl_subtitle.set_max_width_chars(42)
        self.lbl_subtitle.get_style_context().add_class("hp-subtitle")
        text_box.pack_start(self.lbl_title, False, False, 0)
        text_box.pack_start(self.lbl_subtitle, False, False, 0)
        status_card.pack_start(text_box, True, True, 0)
        outer.pack_start(status_card, False, False, 0)

        # --- Pesan error (tersembunyi secara default) ---
        self.lbl_error = Gtk.Label(xalign=0)
        self.lbl_error.set_line_wrap(True)
        self.lbl_error.set_max_width_chars(56)
        self.lbl_error.get_style_context().add_class("hp-error-bar")
        self.lbl_error.set_no_show_all(True)
        self.lbl_error.hide()
        outer.pack_start(self.lbl_error, False, False, 0)

        # --- Tombol utama + spinner ---
        action_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.btn_toggle = Gtk.Button(label="Mulai Kamera")
        self.btn_toggle.set_image(
            Gtk.Image.new_from_icon_name(ctl.ICON_ACTIVE, Gtk.IconSize.BUTTON)
        )
        self.btn_toggle.set_always_show_image(True)
        self.btn_toggle.set_size_request(-1, 42)
        self.btn_toggle.get_style_context().add_class("hp-main-button")
        self.btn_toggle.get_style_context().add_class("hp-start")
        self.btn_toggle.connect("clicked", self._on_toggle_stream_clicked)
        action_row.pack_start(self.btn_toggle, True, True, 0)

        self.spinner = Gtk.Spinner()
        self.spinner.set_no_show_all(True)
        self.spinner.hide()
        action_row.pack_start(self.spinner, False, False, 0)
        outer.pack_start(action_row, False, False, 0)

        # --- Kartu informasi ---
        info_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        info_card.get_style_context().add_class("hp-card")
        lbl_info = Gtk.Label(label="INFORMASI", xalign=0)
        lbl_info.get_style_context().add_class("hp-section-title")
        info_card.pack_start(lbl_info, False, False, 0)

        info_grid = Gtk.Grid(column_spacing=16, row_spacing=5)
        rows = [
            ("hp", "HP"),
            ("connection", "Koneksi"),
            ("screen", "Layar HP"),
            ("virtual", "Kamera virtual"),
            ("auto", "Mode otomatis"),
        ]
        for idx, (key, text) in enumerate(rows):
            lbl_k = Gtk.Label(label=text, xalign=0)
            lbl_k.get_style_context().add_class("hp-row-label")
            lbl_v = Gtk.Label(label="-", xalign=0)
            lbl_v.get_style_context().add_class("hp-row-value")
            lbl_v.set_hexpand(True)
            lbl_v.set_line_wrap(True)
            lbl_v.set_max_width_chars(38)
            info_grid.attach(lbl_k, 0, idx, 1, 1)
            info_grid.attach(lbl_v, 1, idx, 1, 1)
            self._widgets[f"val_{key}"] = lbl_v
        info_card.pack_start(info_grid, False, False, 0)
        outer.pack_start(info_card, False, False, 0)

        # --- Kartu preferensi ---
        pref_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        pref_card.get_style_context().add_class("hp-card")
        lbl_pref = Gtk.Label(label="KAMERA & PREFERENSI", xalign=0)
        lbl_pref.get_style_context().add_class("hp-section-title")
        pref_card.pack_start(lbl_pref, False, False, 0)

        combo_grid = Gtk.Grid(column_spacing=14, row_spacing=8)
        lbl_cam = Gtk.Label(label="Kamera", xalign=0)
        lbl_cam.get_style_context().add_class("hp-row-label")
        self.combo_camera = Gtk.ComboBoxText()
        for value, label in ctl.CAMERAS:
            self.combo_camera.append(value, label)
        self.combo_camera.set_hexpand(True)
        self.combo_camera.connect("changed", self._on_combo_changed)
        combo_grid.attach(lbl_cam, 0, 0, 1, 1)
        combo_grid.attach(self.combo_camera, 1, 0, 1, 1)

        lbl_size = Gtk.Label(label="Resolusi", xalign=0)
        lbl_size.get_style_context().add_class("hp-row-label")
        self.combo_size = Gtk.ComboBoxText()
        for value in self._size_options:
            self.combo_size.append(value, SIZE_LABELS.get(value, value))
        self.combo_size.set_hexpand(True)
        self.combo_size.connect("changed", self._on_combo_changed)
        combo_grid.attach(lbl_size, 0, 1, 1, 1)
        combo_grid.attach(self.combo_size, 1, 1, 1, 1)
        pref_card.pack_start(combo_grid, False, False, 0)

        pref_card.pack_start(Gtk.Separator(), False, False, 0)

        self.sw_auto = self._add_switch_row(
            pref_card,
            "Mode otomatis",
            "Deteksi & aktifkan kamera begitu HP tersambung.",
            self._on_auto_switch_changed,
        )
        self.sw_autostart = self._add_switch_row(
            pref_card,
            "Jalankan panel saat login",
            "Ikon kamera di top bar muncul otomatis saat login.",
            self._on_autostart_switch_changed,
        )
        outer.pack_start(pref_card, False, False, 0)

        # --- Footer ---
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.lbl_footer = Gtk.Label(label="", xalign=0)
        self.lbl_footer.get_style_context().add_class("hp-footer")
        footer.pack_start(self.lbl_footer, True, True, 0)
        btn_hide = Gtk.Button(label="Sembunyikan ke Panel")
        btn_hide.set_relief(Gtk.ReliefStyle.NONE)
        btn_hide.get_style_context().add_class("hp-hide-button")
        btn_hide.connect("clicked", lambda *_: win.hide())
        footer.pack_end(btn_hide, False, False, 0)
        outer.pack_start(footer, False, False, 0)

        self.window = win
        self._apply_busy()

    def _add_switch_row(
        self,
        parent: Gtk.Box,
        title: str,
        description: str,
        handler: Callable[[Gtk.Switch, Gtk.StateFlags], None],
    ) -> Gtk.Switch:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        lbl_t = Gtk.Label(label=title, xalign=0)
        lbl_t.get_style_context().add_class("hp-row-value")
        lbl_d = Gtk.Label(label=description, xalign=0)
        lbl_d.set_line_wrap(True)
        lbl_d.set_max_width_chars(38)
        lbl_d.get_style_context().add_class("hp-row-label")
        texts.pack_start(lbl_t, False, False, 0)
        texts.pack_start(lbl_d, False, False, 0)
        row.pack_start(texts, True, True, 0)
        sw = Gtk.Switch()
        sw.set_valign(Gtk.Align.CENTER)
        sw.connect("notify::active", handler)
        row.pack_end(sw, False, False, 0)
        parent.pack_start(row, False, False, 0)
        return sw

    def show_window(self) -> None:
        if self.window is None:
            return
        self.window.show_all()
        self.window.present()
        self._apply_busy()

    def _on_window_delete(self, *_args: Any) -> bool:
        if self.window is not None:
            self.window.hide()
        return True

    def quit_app(self) -> None:
        self.release()
        self.quit()

    # ---------- status & refresh ----------

    def _set_error(self, message: str) -> None:
        self._error = (message or "").strip()
        if self._error:
            self.lbl_error.set_text(self._error)
            self.lbl_error.show()
        else:
            self.lbl_error.set_text("")
            self.lbl_error.hide()

    def _refresh_async(self) -> None:
        if self.busy or self._refreshing:
            return
        self._refreshing = True

        def worker() -> None:
            try:
                status = self.controller.get_status()
                error = None
            except Exception as exc:  # noqa: BLE001 - tampilkan ke pengguna
                status = None
                error = str(exc)
            GLib.idle_add(self._status_loaded, status, error)

        threading.Thread(target=worker, daemon=True).start()

    def _status_loaded(
        self, status: Optional[dict[str, Any]], error: Optional[str]
    ) -> bool:
        self._refreshing = False
        if self.busy:
            # Aksi sedang berjalan; hasil poll lama tidak dipakai.
            return False
        if error or not status:
            self._set_error(error or "Gagal membaca status backend.")
            return False
        self._set_error("")
        self.status = status
        self.view = ctl.derive_state(status)
        self._apply_status()
        return False

    def _apply_status(self) -> None:
        view = self.view
        if view is None:
            return
        self._updating = True
        try:
            # --- tray ---
            if self.indicator is not None:
                self.indicator.set_icon_full(view["icon"], f"HP Kamera: {view['title']}")
                self.indicator.set_title(f"HP Kamera \u2014 {view['title']}")
            header = view["title"]
            if view["connected"]:
                header = f"{view['title']} \u2014 {view['model']}"
            self.mi_header.set_label(header)
            self.mi_stream.set_active(bool(view["active"]))
            for cam, item in self._cam_items.items():
                item.set_active(cam == view["camera"])
            if view["size"] in self._size_items:
                self._size_items[view["size"]].set_active(True)
            self.mi_auto.set_active(bool(view["auto_enabled"]))

            # --- jendela ---
            self.img_status.set_from_icon_name(view["icon"], Gtk.IconSize.LARGE_TOOLBAR)
            for cls in ("active", "warning", "idle", "off"):
                self.status_icon_box.get_style_context().remove_class(cls)
            self.status_icon_box.get_style_context().add_class(view["level"])
            self.lbl_title.set_text(view["title"])
            self.lbl_subtitle.set_text(view["subtitle"])

            ctx = self.btn_toggle.get_style_context()
            if view["active"]:
                self.btn_toggle.set_label("Hentikan Kamera")
                self.btn_toggle.set_image(
                    Gtk.Image.new_from_icon_name(ctl.ICON_OFF, Gtk.IconSize.BUTTON)
                )
                ctx.remove_class("hp-start")
                ctx.add_class("hp-stop")
            else:
                self.btn_toggle.set_label("Mulai Kamera")
                self.btn_toggle.set_image(
                    Gtk.Image.new_from_icon_name(ctl.ICON_ACTIVE, Gtk.IconSize.BUTTON)
                )
                ctx.remove_class("hp-stop")
                ctx.add_class("hp-start")

            model = view["model"] if view["connected"] else "-"
            serial = view["serial"]
            self._widgets["val_hp"].set_text(
                f"{model} ({serial})" if model != "-" and serial else model
            )
            self._widgets["val_connection"].set_text(view["mode"] if view["connected"] else "-")
            if view["connected"]:
                self._widgets["val_screen"].set_text(
                    "Terkunci" if view["locked"] else "Terbuka"
                )
            elif view["unauthorized"]:
                self._widgets["val_screen"].set_text("Menunggu izin debugging")
            else:
                self._widgets["val_screen"].set_text("-")
            if view["device_exists"]:
                self._widgets["val_virtual"].set_text(
                    f"{view['device_path']} ({view['device_label']})"
                )
            else:
                self._widgets["val_virtual"].set_text(
                    f"{view['device_path']} (modul belum dimuat)"
                )
            self._widgets["val_virtual"].set_tooltip_text(
                f"Format: {view['format']}"
            )

            auto_text = ctl.auto_status_text(self.status or {})
            self._widgets["val_auto"].set_text(auto_text)

            # Combo kamera/resolusi
            if self.combo_camera.get_active_id() != view["camera"]:
                self.combo_camera.set_active_id(view["camera"])
            size = view["size"]
            if size not in self._size_options:
                self._size_options.append(size)
                self.combo_size.append(size, SIZE_LABELS.get(size, size))
            if self.combo_size.get_active_id() != size:
                self.combo_size.set_active_id(size)

            self.sw_auto.set_active(bool(view["auto_enabled"]))
            self.sw_autostart.set_active(ctl.autostart_enabled())
        finally:
            self._updating = False
        self._apply_busy()

    def _apply_busy(self) -> None:
        busy = self.busy
        self.spinner.set_visible(busy)
        if busy:
            self.spinner.start()
        else:
            self.spinner.stop()
        if self.window is not None:
            self.btn_toggle.set_sensitive(not busy)
            self.combo_camera.set_sensitive(not busy)
            self.combo_size.set_sensitive(not busy)
            self.sw_auto.set_sensitive(not busy)
            self.sw_autostart.set_sensitive(not busy)
        self.mi_stream.set_sensitive(not busy)
        for item in self._cam_items.values():
            item.set_sensitive(not busy)
        for item in self._size_items.values():
            item.set_sensitive(not busy)
        self.mi_auto.set_sensitive(not busy)
        self.lbl_footer.set_text(
            f"{self.busy_text}\u2026" if busy else "Siap \u2022 panel top bar aktif"
        )

    # ---------- aksi ----------

    def _run_action(
        self,
        label: str,
        func: Callable[[], Any],
        on_done: Optional[Callable[[Any], None]] = None,
    ) -> None:
        if self.busy:
            return
        self.busy = True
        self.busy_text = label
        self._set_error("")
        self._apply_busy()

        def worker() -> None:
            try:
                result = func()
                error = None
            except Exception as exc:  # noqa: BLE001 - tampilkan ke pengguna
                result = None
                error = str(exc)
            GLib.idle_add(self._action_finished, result, error, on_done)

        threading.Thread(target=worker, daemon=True).start()

    def _action_finished(
        self,
        result: Any,
        error: Optional[str],
        on_done: Optional[Callable[[Any], None]],
    ) -> bool:
        self.busy = False
        self.busy_text = ""
        if error:
            self._set_error(error)
        elif on_done is not None:
            try:
                on_done(result)
            except Exception as exc:  # noqa: BLE001
                self._set_error(str(exc))
        self._apply_busy()
        self._refresh_async()
        return False

    def _current_camera(self) -> str:
        return (
            self.combo_camera.get_active_id()
            or (self.view or {}).get("camera")
            or "depan"
        )

    def _current_size(self) -> str:
        return (
            self.combo_size.get_active_id()
            or (self.view or {}).get("size")
            or "1280x720"
        )

    def _start_stream(self) -> None:
        camera, size = self._current_camera(), self._current_size()
        self._run_action(
            "Menyalakan kamera", lambda: self.controller.start(camera, size)
        )

    def _stop_stream(self) -> None:
        self._run_action("Menghentikan kamera", self.controller.stop)

    def _on_toggle_stream_clicked(self, *_args: Any) -> None:
        if self.busy:
            return
        if self.view and self.view["active"]:
            self._stop_stream()
        else:
            self._start_stream()

    def _on_menu_stream_toggled(self, item: Gtk.CheckMenuItem) -> None:
        if self._updating or self.busy:
            return
        desired = item.get_active()
        current = bool(self.view and self.view["active"])
        if desired == current:
            return
        if desired:
            self._start_stream()
        else:
            self._stop_stream()

    def _apply_camera_size(self, camera: str, size: str) -> None:
        if self.busy:
            return
        was_active = bool(self.view and self.view["active"])

        def action() -> str:
            self.controller.preset(camera, size)
            if was_active:
                return self.controller.start(camera, size)
            return ""

        label = "Menerapkan kamera" if was_active else "Menyimpan pilihan"
        self._run_action(label, action)

    def _on_combo_changed(self, *_args: Any) -> None:
        if self._updating or self.busy or self.view is None:
            return
        camera, size = self._current_camera(), self._current_size()
        view = self.view
        if camera == view["camera"] and size == view["size"]:
            return
        self._apply_camera_size(camera, size)

    def _on_menu_camera_toggled(
        self, item: Gtk.RadioMenuItem, camera: str
    ) -> None:
        if self._updating or self.busy or not item.get_active():
            return
        if self.view is None or camera == self.view["camera"]:
            return
        self._apply_camera_size(camera, self._current_size())

    def _on_menu_size_toggled(
        self, item: Gtk.RadioMenuItem, size: str
    ) -> None:
        if self._updating or self.busy or not item.get_active():
            return
        if self.view is None or size == self.view["size"]:
            return
        self._apply_camera_size(self._current_camera(), size)

    def _set_auto(self, enabled: bool) -> None:
        if self.busy:
            return
        label = (
            "Mengaktifkan mode otomatis" if enabled else "Mematikan mode otomatis"
        )
        self._run_action(label, lambda: self.controller.set_auto(enabled))

    def _on_menu_auto_toggled(self, item: Gtk.CheckMenuItem) -> None:
        if self._updating or self.busy:
            return
        self._set_auto(item.get_active())

    def _on_auto_switch_changed(
        self, switch: Gtk.Switch, _pspec: Any
    ) -> None:
        if self._updating or self.busy:
            return
        self._set_auto(switch.get_active())

    def _on_autostart_switch_changed(
        self, switch: Gtk.Switch, _pspec: Any
    ) -> None:
        if self._updating:
            return
        enabled = switch.get_active()
        try:
            ctl.set_autostart(enabled)
        except ctl.BackendError as exc:
            self._set_error(str(exc))
            self._updating = True
            switch.set_active(not enabled)
            self._updating = False
            return
        self._set_error("")


def main() -> int:
    app = HPKameraApplication()
    return app.run([sys.argv[0], *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
