#!/usr/bin/env python3
"""HP Kamera — aplikasi panel top bar & jendela kontrol (GTK 3 + AppIndicator)."""
from __future__ import annotations

import math
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("AyatanaAppIndicator3", "0.1")

from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hp_kamera_ctl as ctl  # noqa: E402
import hp_kamera_prefs as prefs  # noqa: E402
import hp_kamera_preview as preview  # noqa: E402

SIZE_LABELS = {
    "1280x720": "1280 × 720 (HD)",
    "640x480": "640 × 480 (VGA)",
    "1280x960": "1280 × 960 (4:3)",
    "1920x1080": "1920 × 1080 (Full HD)",
}

PLACEHOLDER_PAGES = [
    ("waiting", ctl.ICON_OFF, "muted", "Menunggu HP", "Sambungkan HP lewat USB atau Wi-Fi."),
    ("idle", ctl.ICON_IDLE, "info", "HP terhubung", "Kamera siap dinyalakan."),
    ("paused", ctl.ICON_OFF, "muted", "Kamera dihentikan", "Mode otomatis dijeda."),
    ("locked", ctl.ICON_WARNING, "warn", "Layar HP terkunci", "Buka kunci layar HP agar kamera bisa dipakai."),
    ("unauthorized", ctl.ICON_WARNING, "warn", "Izin debugging diperlukan", "Ketuk Izinkan pada dialog debugging di HP."),
    (
        "unavailable",
        ctl.ICON_WARNING,
        "warn",
        "Pratinjau tidak tersedia",
        "Pasang GStreamer (gstreamer1.0-gtk3, gir1.2-gstreamer-1.0) untuk melihat pratinjau kamera.",
    ),
]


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


def _pretty_size(size: str) -> str:
    return (size or "-").replace("x", "×").replace("X", "×")


ISLAND_MARKER_MAX_AGE = 8.0


def _island_marker_dir() -> Path:
    return Path(GLib.get_user_cache_dir()) / "hp-kamera"


def _set_island_hidden(hidden: bool) -> None:
    """Beri tahu ekstensi island agar ikut keluar (sembunyi) saat aplikasi keluar."""
    path = _island_marker_dir() / "island-hidden"
    try:
        if hidden:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("hidden\n", encoding="utf-8")
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass


def _shell_extension_enabled() -> bool:
    """Benar bila ekstensi island GNOME aktif di Shell yang berjalan.

    Ekstensi memperbarui penanda `island-active` tiap polling (±2,5 dtk);
    penanda yang lebih tua dari 8 dtk dianggap basi (Shell mati/ekstensi
    dinonaktifkan) sehingga AppIndicator cadangan dipakai lagi.
    """
    try:
        mtime = (_island_marker_dir() / "island-active").stat().st_mtime
    except OSError:
        return False
    return (time.time() - mtime) <= ISLAND_MARKER_MAX_AGE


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
        self.add_main_option(
            "quit", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
            "Keluar dari aplikasi", None,
        )

        self.controller = ctl.BackendController()
        self._prefs = prefs.load_prefs()
        self._prefs_mtime = self._prefs_file_mtime()
        self.lang = self._prefs["lang"]
        self.theme = self._prefs["theme"]
        self.status: Optional[dict[str, Any]] = None
        self.view: Optional[dict[str, Any]] = None
        self.busy = False
        self.busy_text = ""
        self._i18n_labels: list[tuple[Any, str]] = []
        self._i18n_tooltips: list[tuple[Gtk.Widget, str]] = []
        self._updating = False
        self._refreshing = False
        self._error = ""
        self._placeholder_key = "waiting"
        self._feed_state = "idle"
        self._pulse_t = 0.0

        self.window: Optional[Gtk.ApplicationWindow] = None
        self.indicator: Optional[AppIndicator.Indicator] = None
        self.menu: Optional[Gtk.Menu] = None
        self.feed: Optional[preview.CameraFeed] = None
        self.btn_theme: Optional[Gtk.Button] = None
        self.btn_lang: Optional[Gtk.Button] = None
        self.btn_quit: Optional[Gtk.Button] = None
        self.theme_icon: Optional[Gtk.Image] = None
        self.lbl_format: Optional[Gtk.Label] = None
        self._cam_buttons: dict[str, Gtk.ToggleButton] = {}
        self._size_buttons: dict[str, Gtk.ToggleButton] = {}
        self._cam_items: dict[str, Gtk.RadioMenuItem] = {}
        self._size_items: dict[str, Gtk.RadioMenuItem] = {}
        self._placeholder_pages: dict[str, dict[str, Any]] = {}
        self._tiles: dict[str, dict[str, Gtk.Label]] = {}
        self._size_options = list(ctl.SIZES)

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
        GLib.timeout_add(55, self._pulse_tick)
        self._refresh_async()

    def do_command_line(self, command_line: Gio.ApplicationCommandLine) -> int:
        options = command_line.get_options_dict()
        if options.contains("quit"):
            self.quit_app()
            return 0
        _set_island_hidden(False)
        tray_only = options.contains("tray")
        if self.window is not None and not tray_only:
            self.show_window()
        return 0

    # ---------- preferensi (tema & bahasa) ----------

    @staticmethod
    def _prefs_file_mtime() -> float:
        try:
            return prefs.prefs_path().stat().st_mtime
        except OSError:
            return 0.0

    def _t(self, text: str, **kwargs: Any) -> str:
        return prefs.translate(self.lang, text, **kwargs)

    def _tr(self, widget: Any, text: str) -> Any:
        """Daftarkan label/menu item statis agar ikut berubah saat ganti bahasa."""
        self._i18n_labels.append((widget, text))
        widget.set_label(self._t(text))
        return widget

    def _tip(self, widget: Gtk.Widget, text: str) -> Gtk.Widget:
        self._i18n_tooltips.append((widget, text))
        widget.set_tooltip_text(self._t(text))
        return widget

    def _apply_i18n(self) -> None:
        for widget, text in self._i18n_labels:
            widget.set_label(self._t(text))
        for widget, text in self._i18n_tooltips:
            widget.set_tooltip_text(self._t(text))

    def _apply_theme(self) -> None:
        if self.window is None:
            return
        ctx = self.window.get_style_context()
        if self.theme == "light":
            ctx.add_class("light")
        else:
            ctx.remove_class("light")
        if self.btn_theme is not None:
            self.btn_theme.set_tooltip_text(
                self._t("Mode gelap") if self.theme == "light" else self._t("Mode terang")
            )
            self.theme_icon.set_from_icon_name(
                "weather-clear-night-symbolic"
                if self.theme == "light"
                else "weather-clear-symbolic",
                Gtk.IconSize.BUTTON,
            )

    def _save_prefs(self) -> None:
        self._prefs = prefs.save_prefs(theme=self.theme, lang=self.lang)
        self._prefs_mtime = self._prefs_file_mtime()

    def _apply_language(self) -> None:
        self._apply_i18n()
        for cam, btn in self._cam_buttons.items():
            btn.set_label(ctl.camera_label(cam, short=True, lang=self.lang))
            btn.set_tooltip_text(f"{self._t('Kamera')} {ctl.camera_label(cam, lang=self.lang)}")
        for size, btn in self._size_buttons.items():
            btn.set_tooltip_text(self._t("{size} piksel", size=_pretty_size(size)))
        for cam, item in self._cam_items.items():
            item.set_label(ctl.camera_label(cam, lang=self.lang))
        if self.btn_lang is not None:
            self.btn_lang.set_label("ID" if self.lang == "id" else "EN")
            self.btn_lang.set_tooltip_text(
                "Bahasa: Indonesia (klik untuk English)"
                if self.lang == "id"
                else "Language: English (click for Indonesian)"
            )
        self._apply_theme()
        if self.status is not None:
            self.view = ctl.derive_state(self.status, lang=self.lang)
            if self.busy:
                self._update_toggle_button()
            else:
                self._apply_status()
        else:
            if self.lbl_header is not None:
                self.lbl_header.set_label(self._t("Menyiapkan panel\u2026"))
            self._update_toggle_button()
        if self.lbl_format is not None and self.view is None:
            self.lbl_format.set_label(f"Format {self._t('tidak diketahui')}")

    def _sync_prefs_from_disk(self) -> None:
        mtime = self._prefs_file_mtime()
        if mtime == self._prefs_mtime:
            return
        self._prefs_mtime = mtime
        loaded = prefs.load_prefs()
        lang_changed = loaded["lang"] != self.lang
        theme_changed = loaded["theme"] != self.theme
        self.lang = loaded["lang"]
        self.theme = loaded["theme"]
        self._prefs = loaded
        if theme_changed:
            self._apply_theme()
        if lang_changed:
            self._apply_language()

    def _on_theme_clicked(self, *_args: Any) -> None:
        self.theme = "light" if self.theme == "dark" else "dark"
        self._save_prefs()
        self._apply_theme()

    def _on_lang_clicked(self, *_args: Any) -> None:
        self.lang = "en" if self.lang == "id" else "id"
        self._save_prefs()
        self._apply_language()

    def _poll_tick(self) -> bool:
        self._ensure_indicator()
        self._sync_prefs_from_disk()
        visible = self.window is not None and self.window.get_visible()
        if not self.busy and (visible or self.indicator is not None):
            self._refresh_async()
        return True

    # ---------- tray / top bar ----------

    def _build_indicator(self) -> None:
        menu = Gtk.Menu()

        self.mi_header = Gtk.MenuItem(label="Menunggu HP")
        self.mi_header.set_sensitive(False)
        menu.append(self.mi_header)
        menu.append(Gtk.SeparatorMenuItem())

        self.mi_stream = Gtk.CheckMenuItem()
        self._tr(self.mi_stream, "Kamera menyala")
        self.mi_stream.connect("toggled", self._on_menu_stream_toggled)
        menu.append(self.mi_stream)

        self.mi_cam_menu = Gtk.MenuItem()
        self._tr(self.mi_cam_menu, "Kamera")
        cam_menu = Gtk.Menu()
        self.mi_cam_menu.set_submenu(cam_menu)
        first_cam = None
        for value, _label in ctl.CAMERAS:
            label = ctl.camera_label(value, lang=self.lang)
            if first_cam is None:
                item = Gtk.RadioMenuItem(label=label)
                first_cam = item
            else:
                item = Gtk.RadioMenuItem.new_with_label_from_widget(first_cam, label)
            item.connect("toggled", self._on_menu_camera_toggled, value)
            cam_menu.append(item)
            self._cam_items[value] = item
        menu.append(self.mi_cam_menu)

        self.mi_size_menu = Gtk.MenuItem()
        self._tr(self.mi_size_menu, "Resolusi")
        size_menu = Gtk.Menu()
        self.mi_size_menu.set_submenu(size_menu)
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
        menu.append(self.mi_size_menu)

        menu.append(Gtk.SeparatorMenuItem())

        self.mi_auto = Gtk.CheckMenuItem()
        self._tr(self.mi_auto, "Mode otomatis (deteksi HP)")
        self.mi_auto.connect("toggled", self._on_menu_auto_toggled)
        menu.append(self.mi_auto)

        menu.append(Gtk.SeparatorMenuItem())

        self.item_control = Gtk.MenuItem()
        self._tr(self.item_control, "Panel Kontrol\u2026")
        self.item_control.connect("activate", lambda *_: self.show_window())
        menu.append(self.item_control)

        self.item_refresh = Gtk.MenuItem()
        self._tr(self.item_refresh, "Muat ulang status")
        self.item_refresh.connect("activate", lambda *_: self._refresh_async())
        menu.append(self.item_refresh)

        menu.append(Gtk.SeparatorMenuItem())

        self.item_quit = Gtk.MenuItem()
        self._tr(self.item_quit, "Keluar dari Panel")
        self.item_quit.connect("activate", lambda *_: self.quit_app())
        menu.append(self.item_quit)

        menu.show_all()
        self.menu = menu
        self._ensure_indicator()

    def _ensure_indicator(self) -> None:
        """Tampilkan AppIndicator hanya bila ekstensi island tidak aktif.

        Menu GTK selalu dibangun agar pembaruan status tidak perlu bercabang;
        saat Shell memuat ekstensi island setelah login, ikon AppIndicator
        dibuat PASSIVE (tersembunyi) sehingga hanya ada satu kontrol di top
        bar, lalu diaktifkan lagi bila ekstensi tidak aktif.
        """
        island = _shell_extension_enabled()
        if self.indicator is None:
            if island or self.menu is None:
                return
            self.indicator = AppIndicator.Indicator.new(
                "hp-kamera",
                ctl.ICON_OFF,
                AppIndicator.IndicatorCategory.APPLICATION_STATUS,
            )
            self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
            self.indicator.set_title("HP Kamera")
            self.indicator.set_icon_full(ctl.ICON_OFF, "HP Kamera")
            self.indicator.set_menu(self.menu)
        else:
            self.indicator.set_status(
                AppIndicator.IndicatorStatus.PASSIVE
                if island
                else AppIndicator.IndicatorStatus.ACTIVE
            )

    # ---------- jendela utama ----------

    def _section_label(self, text: str) -> Gtk.Label:
        label = Gtk.Label(xalign=0)
        label.get_style_context().add_class("section-label")
        self._tr(label, text)
        return label

    def _build_placeholder_page(
        self, key: str, icon_name: str, badge_class: str, title: str, subtitle: str
    ) -> Gtk.Box:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        page.set_valign(Gtk.Align.CENTER)
        page.set_halign(Gtk.Align.CENTER)

        badge = Gtk.Box()
        badge.set_size_request(66, 66)
        badge.set_halign(Gtk.Align.CENTER)
        badge.get_style_context().add_class("placeholder-badge")
        badge.get_style_context().add_class(badge_class)
        icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DIALOG)
        icon.set_pixel_size(34)
        badge.pack_start(icon, True, True, 0)
        page.pack_start(badge, False, False, 0)

        title_lbl = Gtk.Label(label=title, halign=Gtk.Align.CENTER, justify=Gtk.Justification.CENTER)
        title_lbl.get_style_context().add_class("placeholder-title")
        title_lbl.set_margin_top(14)
        page.pack_start(title_lbl, False, False, 0)

        sub_lbl = Gtk.Label(label=subtitle, halign=Gtk.Align.CENTER, justify=Gtk.Justification.CENTER)
        sub_lbl.set_line_wrap(True)
        sub_lbl.set_max_width_chars(46)
        sub_lbl.get_style_context().add_class("placeholder-subtitle")
        sub_lbl.set_margin_top(5)
        page.pack_start(sub_lbl, False, False, 0)

        self._placeholder_pages[key] = {"title": title_lbl, "subtitle": sub_lbl}
        return page

    def _build_preview_stage(self) -> Gtk.Box:
        # GtkOverlay tidak menggambar latar CSS di GTK 3, jadi panggung
        # dibungkus GtkBox berkelas "preview-stage" agar latar, border, dan
        # sudut membulatnya benar-benar tampil.
        stage = Gtk.Box()
        stage.get_style_context().add_class("preview-stage")
        stage.set_hexpand(True)
        stage.set_vexpand(True)
        overlay = Gtk.Overlay()
        overlay.set_hexpand(True)
        overlay.set_vexpand(True)
        stage.pack_start(overlay, True, True, 0)

        self.preview_stack = Gtk.Stack()
        self.preview_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.preview_stack.set_transition_duration(280)
        self.preview_stack.set_hexpand(True)
        self.preview_stack.set_vexpand(True)

        # Halaman placeholder (beberapa keadaan, crossfade saat berubah)
        self.placeholder_stack = Gtk.Stack()
        self.placeholder_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.placeholder_stack.set_transition_duration(220)
        self.placeholder_stack.set_hexpand(True)
        self.placeholder_stack.set_vexpand(True)
        for key, icon_name, badge_class, title, subtitle in PLACEHOLDER_PAGES:
            page = self._build_placeholder_page(
                key, icon_name, badge_class, self._t(title), self._t(subtitle)
            )
            self.placeholder_stack.add_named(page, key)
        self.preview_stack.add_named(self.placeholder_stack, "placeholder")

        # Halaman "menyambungkan pratinjau"
        connecting = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        connecting.set_valign(Gtk.Align.CENTER)
        connecting.set_halign(Gtk.Align.CENTER)
        self.connecting_spinner = Gtk.Spinner()
        self.connecting_spinner.set_size_request(34, 34)
        self.connecting_spinner.set_halign(Gtk.Align.CENTER)
        self.connecting_spinner.get_style_context().add_class("preview-spinner")
        self.connecting_spinner.start()
        connecting.pack_start(self.connecting_spinner, False, False, 0)
        conn_title = Gtk.Label()
        self._tr(conn_title, "Menyambungkan pratinjau\u2026")
        conn_title.get_style_context().add_class("placeholder-title")
        connecting.pack_start(conn_title, False, False, 0)
        conn_sub = Gtk.Label()
        self._tr(conn_sub, "Membaca kamera virtual HP_Kamera")
        conn_sub.get_style_context().add_class("placeholder-subtitle")
        connecting.pack_start(conn_sub, False, False, 0)
        self.preview_stack.add_named(connecting, "connecting")

        # Halaman video langsung
        self.feed = preview.CameraFeed(on_state=self._on_feed_state)
        self.preview_stack.add_named(self.feed, "video")
        overlay.add(self.preview_stack)

        # Pil status (kiri atas): LIVE / peringatan
        self.pill_revealer = Gtk.Revealer()
        self.pill_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.pill_revealer.set_transition_duration(220)
        self.pill_revealer.set_halign(Gtk.Align.START)
        self.pill_revealer.set_valign(Gtk.Align.START)
        self.pill_revealer.set_margin_start(12)
        self.pill_revealer.set_margin_top(12)
        self.pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        self.pill.get_style_context().add_class("status-pill")
        self.pill.set_valign(Gtk.Align.CENTER)
        self.live_dot = Gtk.Box()
        self.live_dot.set_size_request(8, 8)
        self.live_dot.set_valign(Gtk.Align.CENTER)
        self.live_dot.get_style_context().add_class("pulse-dot")
        self.pill.pack_start(self.live_dot, False, False, 0)
        self.pill_label = Gtk.Label(label="LIVE")
        self.pill_label.set_valign(Gtk.Align.CENTER)
        self.pill_label.get_style_context().add_class("pill-label")
        self.pill.pack_start(self.pill_label, False, False, 0)
        self.pill_revealer.add(self.pill)
        self.pill_revealer.show_all()
        self.pill_revealer.set_reveal_child(False)
        overlay.add_overlay(self.pill_revealer)
        overlay.set_overlay_pass_through(self.pill_revealer, True)

        # Bar informasi (kanan bawah): model, kamera, ukuran, mode koneksi
        self.info_revealer = Gtk.Revealer()
        self.info_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        self.info_revealer.set_transition_duration(240)
        self.info_revealer.set_halign(Gtk.Align.FILL)
        self.info_revealer.set_valign(Gtk.Align.END)
        self.info_revealer.set_margin_start(12)
        self.info_revealer.set_margin_end(12)
        self.info_revealer.set_margin_bottom(12)
        info_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        info_bar.get_style_context().add_class("preview-info")
        info_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        info_text.set_hexpand(True)
        self.info_model = Gtk.Label(label="HP", xalign=0)
        self.info_model.set_ellipsize(Pango.EllipsizeMode.END)
        self.info_model.get_style_context().add_class("info-model")
        self.info_detail = Gtk.Label(label="", xalign=0)
        self.info_detail.set_ellipsize(Pango.EllipsizeMode.END)
        self.info_detail.get_style_context().add_class("info-detail")
        info_text.pack_start(self.info_model, False, False, 0)
        info_text.pack_start(self.info_detail, False, False, 0)
        info_bar.pack_start(info_text, True, True, 0)
        self.info_mode = Gtk.Label(label="USB")
        self.info_mode.set_valign(Gtk.Align.CENTER)
        self.info_mode.get_style_context().add_class("mode-badge")
        info_bar.pack_end(self.info_mode, False, False, 0)
        self.info_revealer.add(info_bar)
        self.info_revealer.show_all()
        self.info_revealer.set_reveal_child(False)
        overlay.add_overlay(self.info_revealer)
        overlay.set_overlay_pass_through(self.info_revealer, True)
        return stage

    def _build_tile(self, title: str) -> tuple[Gtk.Box, dict[str, Gtk.Label]]:
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        tile.get_style_context().add_class("stat-tile")
        tile.set_hexpand(True)
        lbl_title = Gtk.Label(xalign=0)
        self._tr(lbl_title, title)
        lbl_title.get_style_context().add_class("stat-title")
        lbl_value = Gtk.Label(label="\u2014", xalign=0)
        lbl_value.set_ellipsize(Pango.EllipsizeMode.END)
        lbl_value.get_style_context().add_class("stat-value")
        lbl_sub = Gtk.Label(label="", xalign=0)
        lbl_sub.set_ellipsize(Pango.EllipsizeMode.END)
        lbl_sub.get_style_context().add_class("stat-sub")
        tile.pack_start(lbl_title, False, False, 0)
        tile.pack_start(lbl_value, False, False, 0)
        tile.pack_start(lbl_sub, False, False, 0)
        return tile, {"value": lbl_value, "sub": lbl_sub}

    def _build_switch_row(
        self, title: str, subtitle: str, handler: Callable[[Gtk.Switch, Any], None]
    ) -> tuple[Gtk.Box, Gtk.Switch]:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        texts.set_hexpand(True)
        lbl_t = Gtk.Label(xalign=0)
        self._tr(lbl_t, title)
        lbl_t.get_style_context().add_class("row-title")
        lbl_d = Gtk.Label(xalign=0)
        self._tr(lbl_d, subtitle)
        lbl_d.set_line_wrap(True)
        lbl_d.set_max_width_chars(34)
        lbl_d.get_style_context().add_class("row-sub")
        texts.pack_start(lbl_t, False, False, 0)
        texts.pack_start(lbl_d, False, False, 0)
        row.pack_start(texts, True, True, 0)
        sw = Gtk.Switch()
        sw.set_valign(Gtk.Align.CENTER)
        sw.connect("notify::active", handler)
        row.pack_end(sw, False, False, 0)
        return row, sw

    def _make_size_button(self, size: str) -> Gtk.ToggleButton:
        preset = ctl.size_preset(size)
        btn = Gtk.ToggleButton()
        btn.get_style_context().add_class("res-chip")
        btn.set_tooltip_text(self._t("{size} piksel", size=_pretty_size(size)))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.set_halign(Gtk.Align.CENTER)
        name = Gtk.Label(label=preset.get("name") or size)
        name.get_style_context().add_class("res-name")
        tag = Gtk.Label(label=preset.get("tag") or "")
        tag.get_style_context().add_class("res-tag")
        box.pack_start(name, False, False, 0)
        box.pack_start(tag, False, False, 0)
        btn.add(box)
        btn.connect("toggled", self._on_size_button_toggled, size)
        self._size_buttons[size] = btn
        return btn

    def _ensure_size_button(self, size: str) -> None:
        if size in self._size_buttons:
            return
        btn = self._make_size_button(size)
        idx = len(self._size_buttons) - 1
        self._size_grid.attach(btn, idx % 2, idx // 2, 1, 1)
        if size not in self._size_options:
            self._size_options.append(size)
        btn.show_all()

    def _build_side_panel(self) -> Gtk.Box:
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        side.get_style_context().add_class("side-panel")
        side.set_size_request(292, -1)
        side.set_vexpand(True)

        lbl_cam = self._section_label("KAMERA")
        lbl_cam.set_margin_bottom(6)
        side.pack_start(lbl_cam, False, False, 0)

        cam_group = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        cam_group.set_homogeneous(True)
        cam_group.get_style_context().add_class("segmented")
        cam_group.set_margin_bottom(15)
        for cam, _label in ctl.CAMERAS:
            btn = Gtk.ToggleButton(label=ctl.camera_label(cam, short=True, lang=self.lang))
            btn.get_style_context().add_class("seg-btn")
            btn.set_tooltip_text(
                f"{self._t('Kamera')} {ctl.camera_label(cam, lang=self.lang)}"
            )
            btn.connect("toggled", self._on_camera_button_toggled, cam)
            cam_group.pack_start(btn, True, True, 0)
            self._cam_buttons[cam] = btn
        side.pack_start(cam_group, False, False, 0)

        lbl_res = self._section_label("RESOLUSI")
        lbl_res.set_margin_bottom(6)
        side.pack_start(lbl_res, False, False, 0)

        self._size_grid = Gtk.Grid()
        self._size_grid.set_column_homogeneous(True)
        self._size_grid.set_row_homogeneous(True)
        self._size_grid.set_column_spacing(8)
        self._size_grid.set_row_spacing(8)
        self._size_grid.set_margin_bottom(15)
        for idx, size in enumerate(self._size_options):
            btn = self._make_size_button(size)
            self._size_grid.attach(btn, idx % 2, idx // 2, 1, 1)
        side.pack_start(self._size_grid, False, False, 0)

        divider = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        divider.get_style_context().add_class("hp-divider")
        side.pack_start(divider, False, False, 0)

        row_auto, self.sw_auto = self._build_switch_row(
            "Mode otomatis",
            "Aktifkan kamera begitu HP tersambung.",
            self._on_auto_switch_changed,
        )
        row_auto.set_margin_bottom(12)
        side.pack_start(row_auto, False, False, 0)

        row_login, self.sw_autostart = self._build_switch_row(
            "Jalankan saat login",
            "Ikon panel muncul otomatis setelah login.",
            self._on_autostart_switch_changed,
        )
        side.pack_start(row_login, False, False, 0)

        hint = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        hint.get_style_context().add_class("hint-card")
        hint.set_margin_top(14)
        hint.set_vexpand(True)
        hint.set_valign(Gtk.Align.FILL)
        hint_icon = Gtk.Image.new_from_icon_name(
            "camera-video-symbolic", Gtk.IconSize.BUTTON
        )
        hint_icon.set_valign(Gtk.Align.CENTER)
        hint_icon.get_style_context().add_class("hint-icon")
        hint_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hint_text.set_hexpand(True)
        hint_text.set_valign(Gtk.Align.CENTER)
        hint_title = Gtk.Label(xalign=0)
        self._tr(hint_title, "Pakai di aplikasi")
        hint_title.get_style_context().add_class("hint-title")
        hint_body = Gtk.Label(xalign=0)
        self._tr(hint_body, "Pilih kamera HP_Kamera di Zoom, Meet, atau browser.")
        hint_body.set_line_wrap(True)
        hint_body.set_max_width_chars(30)
        hint_body.get_style_context().add_class("hint-body")
        hint_text.pack_start(hint_title, False, False, 0)
        hint_text.pack_start(hint_body, False, False, 0)
        hint.pack_start(hint_icon, False, False, 0)
        hint.pack_start(hint_text, True, True, 0)
        side.pack_start(hint, False, False, 0)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.lbl_format = Gtk.Label(label=f"Format {self._t('tidak diketahui')}", xalign=0)
        self.lbl_format.set_ellipsize(Pango.EllipsizeMode.END)
        self.lbl_format.get_style_context().add_class("side-footer")
        ver = Gtk.Label(label=f"v{ctl.APP_VERSION}", xalign=1)
        ver.get_style_context().add_class("side-footer")
        footer.pack_start(self.lbl_format, True, True, 0)
        footer.pack_end(ver, False, False, 0)
        footer.set_margin_top(10)
        side.pack_end(footer, False, False, 0)
        return side

    def _build_window(self) -> None:
        win = Gtk.ApplicationWindow(application=self)
        win.set_title("HP Kamera")
        win.set_default_size(900, 524)
        win.set_size_request(800, 500)
        win.set_icon_name("hp-kamera")
        win.get_style_context().add_class("hp-window")
        win.connect("delete-event", self._on_window_delete)

        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_decoration_layout(":close")
        header.get_style_context().add_class("hp-header")
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        title_box.set_valign(Gtk.Align.CENTER)
        lbl_app = Gtk.Label(label="HP Kamera")
        lbl_app.get_style_context().add_class("hp-app-title")
        self.lbl_header = Gtk.Label(label=self._t("Menyiapkan panel\u2026"))
        self.lbl_header.get_style_context().add_class("hp-app-subtitle")
        title_box.pack_start(lbl_app, False, False, 0)
        title_box.pack_start(self.lbl_header, False, False, 0)
        header.set_custom_title(title_box)

        # Tombol header: tema terang/gelap, bahasa ID/EN, keluar aplikasi.
        self.btn_theme = Gtk.Button()
        self.btn_theme.get_style_context().add_class("header-tool")
        self.btn_theme.set_valign(Gtk.Align.CENTER)
        self.theme_icon = Gtk.Image.new_from_icon_name(
            "weather-clear-symbolic", Gtk.IconSize.BUTTON
        )
        self.btn_theme.add(self.theme_icon)
        self.btn_theme.connect("clicked", self._on_theme_clicked)
        header.pack_end(self.btn_theme)

        self.btn_lang = Gtk.Button()
        self.btn_lang.get_style_context().add_class("header-tool")
        self.btn_lang.get_style_context().add_class("header-lang")
        self.btn_lang.set_valign(Gtk.Align.CENTER)
        self.btn_lang.connect("clicked", self._on_lang_clicked)
        header.pack_end(self.btn_lang)

        self.btn_quit = Gtk.Button()
        self.btn_quit.get_style_context().add_class("header-tool")
        self.btn_quit.get_style_context().add_class("header-quit")
        self.btn_quit.set_valign(Gtk.Align.CENTER)
        self.btn_quit.add(Gtk.Image.new_from_icon_name(
            "system-shutdown-symbolic", Gtk.IconSize.BUTTON
        ))
        self._tip(self.btn_quit, "Keluar dari aplikasi")
        self.btn_quit.connect("clicked", lambda *_: self.quit_app())
        header.pack_end(self.btn_quit)

        win.set_titlebar(header)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # Bar pesan error (tersembunyi, muncul dengan animasi slide)
        self.error_revealer = Gtk.Revealer()
        self.error_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.error_revealer.set_transition_duration(220)
        self.error_revealer.set_margin_start(18)
        self.error_revealer.set_margin_end(18)
        self.error_revealer.set_margin_top(14)
        error_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        error_bar.get_style_context().add_class("error-bar")
        error_icon = Gtk.Image.new_from_icon_name(
            "dialog-warning-symbolic", Gtk.IconSize.BUTTON
        )
        error_icon.set_valign(Gtk.Align.START)
        error_icon.set_margin_top(1)
        self.lbl_error = Gtk.Label(xalign=0)
        self.lbl_error.set_line_wrap(True)
        self.lbl_error.set_hexpand(True)
        error_bar.pack_start(error_icon, False, False, 0)
        error_bar.pack_start(self.lbl_error, True, True, 0)
        self.error_revealer.add(error_bar)
        self.error_revealer.show_all()
        self.error_revealer.set_reveal_child(False)
        root.pack_start(self.error_revealer, False, False, 0)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        body.get_style_context().add_class("hp-content")
        body.set_hexpand(True)
        body.set_vexpand(True)

        # ---- Kolom kiri: pratinjau + tombol utama + 3 tile info ----
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        left.set_hexpand(True)
        left.set_vexpand(True)
        self.preview_stage = self._build_preview_stage()
        left.pack_start(self.preview_stage, True, True, 0)

        self.btn_toggle = Gtk.Button()
        self.btn_toggle.get_style_context().add_class("primary-button")
        self.btn_toggle.set_size_request(-1, 48)
        self.btn_toggle.connect("clicked", self._on_toggle_stream_clicked)
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
        btn_box.set_halign(Gtk.Align.CENTER)
        btn_box.set_valign(Gtk.Align.CENTER)
        self.btn_icon_stack = Gtk.Stack()
        self.btn_icon_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.btn_icon_stack.set_transition_duration(160)
        self.btn_icon_stack.set_valign(Gtk.Align.CENTER)
        self.btn_icon = Gtk.Image.new_from_icon_name(
            "media-playback-start-symbolic", Gtk.IconSize.BUTTON
        )
        self.btn_icon.set_pixel_size(20)
        self.btn_spinner = Gtk.Spinner()
        self.btn_spinner.set_valign(Gtk.Align.CENTER)
        self.btn_icon_stack.add_named(self.btn_icon, "icon")
        self.btn_icon_stack.add_named(self.btn_spinner, "spinner")
        self.btn_label = Gtk.Label(label="Mulai Kamera")
        self.btn_label.set_valign(Gtk.Align.CENTER)
        btn_box.pack_start(self.btn_icon_stack, False, False, 0)
        btn_box.pack_start(self.btn_label, False, False, 0)
        self.btn_toggle.add(btn_box)
        left.pack_start(self.btn_toggle, False, False, 0)

        tiles_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        tiles_row.set_homogeneous(True)
        for key, title in (
            ("conn", "KONEKSI"),
            ("screen", "LAYAR HP"),
            ("device", "KAMERA VIRTUAL"),
        ):
            tile, labels = self._build_tile(title)
            tiles_row.pack_start(tile, True, True, 0)
            self._tiles[key] = labels
        left.pack_start(tiles_row, False, False, 0)
        body.pack_start(left, True, True, 0)

        # ---- Kolom kanan: panel kontrol ----
        self.side_panel = self._build_side_panel()
        body.pack_start(self.side_panel, False, False, 0)

        root.pack_start(body, True, True, 0)
        win.add(root)

        self.window = win
        self._apply_language()
        self._apply_theme()
        win.show_all()
        win.hide()
        self._apply_busy()

    def show_window(self) -> None:
        if self.window is None:
            return
        self.window.show()
        self.window.present()
        self._refresh_async()
        self._apply_preview()

    def _on_window_delete(self, *_args: Any) -> bool:
        if self.window is not None:
            self.window.hide()
        self._apply_preview()
        return True

    def quit_app(self) -> None:
        _set_island_hidden(True)
        if self.feed is not None:
            self.feed.stop()
        self.release()
        self.quit()

    # ---------- animasi & pratinjau ----------

    def _pulse_tick(self) -> bool:
        visible = (
            self.window is not None
            and self.window.get_visible()
            and self.pill_revealer.get_reveal_child()
        )
        active = bool(self.view and self.view["active"])
        if active and visible and self._feed_state == "live":
            self._pulse_t += 0.24
            value = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self._pulse_t))
            self.live_dot.set_opacity(value)
        else:
            self._pulse_t = 0.0
            self.live_dot.set_opacity(1.0)
        return True

    def _on_feed_state(self, state: str) -> None:
        self._feed_state = state
        if self.view and self.view["active"]:
            self._style_pill(self.view)
        self._sync_preview_stack()

    def _style_pill(self, view: dict[str, Any]) -> None:
        ctx = self.pill.get_style_context()
        warn = False
        if view["locked"]:
            text, warn = self._t("LAYAR TERKUNCI"), True
        elif self._feed_state == "unavailable":
            text, warn = self._t("TANPA PRATINJAU"), True
        elif self._feed_state != "live":
            text, warn = self._t("MENYAMBUNGKAN"), True
        else:
            text = "LIVE"
        self.pill_label.set_label(text)
        if warn:
            ctx.add_class("warning")
        else:
            ctx.remove_class("warning")

    def _sync_preview_stack(self) -> None:
        view = self.view
        if view is None:
            self.preview_stack.set_visible_child_name("placeholder")
            return
        if not view["active"]:
            self.preview_stack.set_visible_child_name("placeholder")
            return
        if self._feed_state == "live":
            self.preview_stack.set_visible_child_name("video")
        elif self._feed_state == "unavailable":
            self.placeholder_stack.set_visible_child_name("unavailable")
            self.preview_stack.set_visible_child_name("placeholder")
        else:
            self.preview_stack.set_visible_child_name("connecting")

    def _set_placeholder(self, key: str, title: str, subtitle: str) -> None:
        page = self._placeholder_pages.get(key)
        if page is not None:
            page["title"].set_label(title)
            page["subtitle"].set_label(subtitle)
        self._placeholder_key = key
        self.placeholder_stack.set_visible_child_name(key)

    # ---------- status & refresh ----------

    def _set_error(self, message: str) -> None:
        self._error = (message or "").strip()
        if self._error:
            self.lbl_error.set_text(self._error)
            self.error_revealer.set_reveal_child(True)
        else:
            self.error_revealer.set_reveal_child(False)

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
            return False
        if error or not status:
            self._set_error(error or self._t("Gagal membaca status backend."))
            return False
        self._set_error("")
        self.status = status
        self.view = ctl.derive_state(status, lang=self.lang)
        self._apply_status()
        return False

    def _set_toggle_group(self, buttons: dict[str, Gtk.ToggleButton], value: str) -> None:
        for key, btn in buttons.items():
            want = key == value
            if btn.get_active() != want:
                btn.set_active(want)

    def _apply_status(self) -> None:
        view = self.view
        if view is None:
            return
        active = bool(view["active"])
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
            self.mi_stream.set_active(active)
            for cam, item in self._cam_items.items():
                item.set_active(cam == view["camera"])
            if view["size"] in self._size_items:
                self._size_items[view["size"]].set_active(True)
            self.mi_auto.set_active(bool(view["auto_enabled"]))

            # --- header ---
            if active:
                sub = (
                    self._t("Kamera aktif \u00b7 {model}", model=view["model"])
                    if view["connected"]
                    else self._t("Kamera aktif")
                )
            elif view["connected"]:
                sub = f"{view['title']} \u00b7 {view['model']}"
            else:
                sub = view["title"]
            self.lbl_header.set_label(sub)

            # --- pilihan kamera & resolusi ---
            self._set_toggle_group(self._cam_buttons, view["camera"])
            self._ensure_size_button(view["size"])
            self._set_toggle_group(self._size_buttons, view["size"])

            # --- switch ---
            self.sw_auto.set_active(bool(view["auto_enabled"]))
            self.sw_autostart.set_active(ctl.autostart_enabled())

            # --- tile informasi ---
            conn = self._tiles["conn"]
            screen = self._tiles["screen"]
            device = self._tiles["device"]
            screen_ctx = screen["value"].get_style_context()
            if view["connected"]:
                conn["value"].set_text(view["mode"])
                conn["sub"].set_text(view["serial"] or "ADB")
                locked = bool(view["locked"])
                screen["value"].set_text(
                    self._t("Terkunci") if locked else self._t("Terbuka")
                )
                screen["sub"].set_text(
                    self._t("Buka kunci layar HP")
                    if locked
                    else self._t("Siap dipakai")
                )
                if locked:
                    screen_ctx.add_class("warn")
                else:
                    screen_ctx.remove_class("warn")
            elif view["unauthorized"]:
                conn["value"].set_text(self._t("Butuh izin"))
                conn["sub"].set_text(self._t("Ketuk Izinkan di HP"))
                screen["value"].set_text("\u2014")
                screen["sub"].set_text(self._t("Menunggu izin debugging"))
                screen_ctx.remove_class("warn")
            else:
                conn["value"].set_text("\u2014")
                conn["sub"].set_text(self._t("Belum terhubung"))
                screen["value"].set_text("\u2014")
                screen["sub"].set_text(self._t("Belum terhubung"))
                screen_ctx.remove_class("warn")
            if view["device_exists"]:
                device["value"].set_text(view["device_label"])
                device["sub"].set_text(view["device_path"])
            else:
                device["value"].set_text(self._t("Belum dimuat"))
                device["sub"].set_text(view["device_path"])
            self.lbl_format.set_label(
                self._t(
                    "Format {summary}",
                    summary=ctl.format_summary(view["format"], lang=self.lang),
                )
            )
        finally:
            self._updating = False

        self._apply_preview()
        self._apply_busy()

    def _apply_preview(self) -> None:
        """Sinkronkan pratinjau hanya saat jendela terlihat (hemat saat di tray)."""
        view = self.view
        if view is None:
            return
        active = bool(view["active"])
        visible = self.window is not None and self.window.get_visible()
        if active and visible:
            self.feed.set_stream(
                True, device=view["device_path"], ratio=view["frame_ratio"]
            )
            self._style_pill(view)
            self.info_model.set_label(
                view["model"] if view["connected"] else "HP Kamera"
            )
            self.info_detail.set_label(
                f"{ctl.camera_label(view['active_camera'], short=True, lang=self.lang)} \u00b7 "
                f"{_pretty_size(view['active_size'])}"
            )
            self.info_mode.set_label(
                view["mode"] if view["mode"] != "-" else self._t("Kamera")
            )
            self.pill_revealer.set_reveal_child(True)
            self.info_revealer.set_reveal_child(True)
        else:
            self.feed.set_stream(False, ratio=view["frame_ratio"])
            self.pill_revealer.set_reveal_child(False)
            self.info_revealer.set_reveal_child(False)
            if not active:
                self._set_placeholder(
                    ctl.state_key(view), view["title"], view["subtitle"]
                )
        self._sync_preview_stack()

    def _update_toggle_button(self) -> None:
        active = bool(self.view and self.view["active"])
        ctx = self.btn_toggle.get_style_context()
        if active:
            ctx.remove_class("start")
            ctx.add_class("stop")
            icon_name = "media-playback-stop-symbolic"
            text = self._t("Hentikan Kamera")
        else:
            ctx.remove_class("stop")
            ctx.add_class("start")
            icon_name = "media-playback-start-symbolic"
            text = self._t("Mulai Kamera")
        if self.busy:
            self.btn_icon_stack.set_visible_child_name("spinner")
            self.btn_spinner.start()
            self.btn_label.set_label(f"{self._t(self.busy_text)}\u2026")
        else:
            self.btn_spinner.stop()
            self.btn_icon_stack.set_visible_child_name("icon")
            self.btn_icon.set_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
            self.btn_icon.set_pixel_size(18)
            self.btn_label.set_label(text)

    def _apply_busy(self) -> None:
        busy = self.busy
        self.btn_toggle.set_sensitive(not busy)
        for btn in self._cam_buttons.values():
            btn.set_sensitive(not busy)
        for btn in self._size_buttons.values():
            btn.set_sensitive(not busy)
        self.sw_auto.set_sensitive(not busy)
        self.sw_autostart.set_sensitive(not busy)
        self.mi_stream.set_sensitive(not busy)
        for item in self._cam_items.values():
            item.set_sensitive(not busy)
        for item in self._size_items.values():
            item.set_sensitive(not busy)
        self.mi_auto.set_sensitive(not busy)
        self._update_toggle_button()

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
        for cam, btn in self._cam_buttons.items():
            if btn.get_active():
                return cam
        return (self.view or {}).get("camera") or "depan"

    def _current_size(self) -> str:
        for size, btn in self._size_buttons.items():
            if btn.get_active():
                return size
        return (self.view or {}).get("size") or "1280x720"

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
            if was_active:
                # cmd_start sudah menulis last_args; preset terpisah hanya
                # menambah proses dan memperlambat ganti kamera/resolusi.
                return self.controller.start(camera, size)
            return self.controller.preset(camera, size)

        label = "Menerapkan kamera" if was_active else "Menyimpan pilihan"
        self._run_action(label, action)

    def _on_camera_button_toggled(self, btn: Gtk.ToggleButton, camera: str) -> None:
        if self._updating:
            return
        if not btn.get_active():
            if self.view is not None and camera == self.view["camera"]:
                self._updating = True
                try:
                    self._set_toggle_group(self._cam_buttons, camera)
                finally:
                    self._updating = False
            return
        if self.busy or self.view is None or camera == self.view["camera"]:
            if self.view is not None and not self.busy:
                self._updating = True
                try:
                    self._set_toggle_group(self._cam_buttons, self.view["camera"])
                finally:
                    self._updating = False
            return
        self._updating = True
        try:
            self._set_toggle_group(self._cam_buttons, camera)
        finally:
            self._updating = False
        self._apply_camera_size(camera, self._current_size())

    def _on_size_button_toggled(self, btn: Gtk.ToggleButton, size: str) -> None:
        if self._updating:
            return
        if not btn.get_active():
            if self.view is not None and size == self.view["size"]:
                self._updating = True
                try:
                    self._set_toggle_group(self._size_buttons, size)
                finally:
                    self._updating = False
            return
        if self.busy or self.view is None or size == self.view["size"]:
            if self.view is not None and not self.busy:
                self._updating = True
                try:
                    self._set_toggle_group(self._size_buttons, self.view["size"])
                finally:
                    self._updating = False
            return
        self._updating = True
        try:
            self._set_toggle_group(self._size_buttons, size)
        finally:
            self._updating = False
        self._apply_camera_size(self._current_camera(), size)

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
            try:
                switch.set_active(not enabled)
            finally:
                self._updating = False
            return
        self._set_error("")


def main() -> int:
    # Identitas proses: dipakai Wayland (app_id) dan X11 (WM_CLASS) agar dock
    # mencocokkan hp-kamera.desktop, bukan nama berkas skrip.
    GLib.set_prgname("hp-kamera")
    GLib.set_application_name("HP Kamera")
    Gdk.set_program_class("hp-kamera")
    app = HPKameraApplication()
    return app.run([sys.argv[0], *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
