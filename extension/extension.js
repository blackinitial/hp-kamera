// HP Kamera Island — pill kamera HP di panel top bar GNOME Shell.
// Status dan aksi memakai CLI hp-kamera; jendela kontrol dibuka lewat hp-kamera-app.

import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const UUID = 'hp-kamera@local';
const POLL_MS = 2500;
const PULSE_MS = 70;

const SIZES = [
    {value: '1280x720', name: '720p', hint: 'HD · 16:9'},
    {value: '640x480', name: '480p', hint: 'VGA · 4:3'},
    {value: '1280x960', name: '960p', hint: '4:3'},
    {value: '1920x1080', name: '1080p', hint: 'FHD · 16:9'},
];

const CAMERAS = [
    {value: 'depan', label: 'Depan'},
    {value: 'belakang', label: 'Belakang'},
];

const TONES = ['live', 'warn', 'idle', 'off'];

// Terjemahan Inggris untuk teks UI island (kunci = teks Indonesia).
const EN = {
    'Menunggu HP': 'Waiting for phone',
    'Sambungkan HP lewat USB atau Wi-Fi': 'Connect your phone via USB or Wi-Fi',
    'Layar HP terkunci': 'Phone screen locked',
    'Buka kunci layar HP untuk melanjutkan': 'Unlock the phone screen to continue',
    'Kamera aktif': 'Camera active',
    'Izin debugging': 'Debugging permission',
    'Ketuk Izinkan pada dialog di HP': 'Tap Allow on the dialog on your phone',
    'HP terhubung': 'Phone connected',
    'siap dipakai': 'ready to use',
    'Kamera dihentikan': 'Camera stopped',
    'Mode otomatis dijeda': 'Auto mode paused',
    'KUNCI': 'LOCKED',
    'IZIN': 'PERM',
    'SIAP': 'READY',
    'JEDA': 'PAUSED',
    'Kamera': 'Camera',
    'Siap': 'Ready',
    'Periksa': 'Check',
    'Depan': 'Front',
    'Belakang': 'Back',
    'KAMERA': 'CAMERA',
    'RESOLUSI': 'RESOLUTION',
    'Mulai kamera': 'Start camera',
    'Hentikan kamera': 'Stop camera',
    'Menyalakan…': 'Starting…',
    'Menghentikan…': 'Stopping…',
    'Menerapkan…': 'Applying…',
    'Menyimpan…': 'Saving…',
    'Panel': 'Panel',
    'Mode otomatis': 'Auto mode',
    'Keluar aplikasi': 'Quit app',
    'English': 'English',
    'Bahasa Indonesia': 'Bahasa Indonesia',
};

function t(lang, text, vars = null) {
    let out = lang === 'en' && EN[text] ? EN[text] : text;
    if (vars) {
        for (const [key, value] of Object.entries(vars))
            out = out.replaceAll(`{${key}}`, String(value));
    }
    return out;
}

function prefsPath() {
    return GLib.build_filenamev([
        GLib.get_home_dir(), '.config', 'hp-kamera', 'prefs.json']);
}

function hiddenPath() {
    return GLib.build_filenamev([
        GLib.get_user_cache_dir(), 'hp-kamera', 'island-hidden']);
}

function isHidden() {
    return GLib.file_test(hiddenPath(), GLib.FileTest.EXISTS);
}

function readPrefs() {
    const data = {theme: 'dark', lang: 'id'};
    try {
        const [ok, contents] = GLib.file_get_contents(prefsPath());
        if (!ok)
            return data;
        const raw = JSON.parse(new TextDecoder('utf-8').decode(contents));
        if (raw && (raw.theme === 'dark' || raw.theme === 'light'))
            data.theme = raw.theme;
        if (raw && (raw.lang === 'id' || raw.lang === 'en'))
            data.lang = raw.lang;
    } catch (error) {
        // Berkas preferensi belum ada atau sedang ditulis; pakai bawaan.
    }
    return data;
}

function writePrefs(prefs) {
    const path = prefsPath();
    try {
        GLib.mkdir_with_parents(GLib.path_get_dirname(path), 0o755);
        GLib.file_set_contents(path, JSON.stringify(prefs));
    } catch (error) {
        logError(error, 'HP Kamera: gagal menyimpan preferensi');
    }
}

function findProgram(name) {
    const home = GLib.get_home_dir();
    const candidates = [
        GLib.find_program_in_path(name),
        GLib.build_filenamev([home, '.local', 'bin', name]),
        GLib.build_filenamev(['/usr/local/bin', name]),
        GLib.build_filenamev(['/usr/bin', name]),
    ];
    for (const path of candidates) {
        if (path && GLib.file_test(path, GLib.FileTest.IS_EXECUTABLE))
            return path;
    }
    return null;
}

function setTone(actor, tone) {
    for (const name of TONES)
        actor.remove_style_class_name(`tone-${name}`);
    actor.add_style_class_name(`tone-${tone}`);
}

class HPKameraIsland {
    constructor(onPoll = null) {
        this._cli = findProgram('hp-kamera');
        this._app = findProgram('hp-kamera-app');
        this._onPoll = onPoll;

        this._status = null;
        this._prefs = readPrefs();
        this._tone = '';
        this._busy = false;
        this._busyLabelId = '';
        this._updating = false;
        this._destroyed = false;
        this._pulseT = 0;
        this._pollId = 0;
        this._pulseId = 0;
        this._generation = 0;
        this._desiredCamera = null;
        this._desiredSize = null;
        this._queued = null;
        this._activeOverride = null;
        this._hidden = isHidden();

        this.button = new PanelMenu.Button(0.5, 'HP Kamera', true);
        this.button.add_style_class_name('hp-kamera-panel');
        this.button.visible = !this._hidden;

        this._buildPill();
        this._buildMenu();
        this.button.setMenu(this.menu);
        this._applyTheme();

        this._pollId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, POLL_MS, () => {
            this._poll();
            return GLib.SOURCE_CONTINUE;
        });
        this._pulseId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, PULSE_MS, () => this._pulse());

        this._poll();
    }

    destroy() {
        this._destroyed = true;
        if (this._pollId) {
            GLib.source_remove(this._pollId);
            this._pollId = 0;
        }
        if (this._pulseId) {
            GLib.source_remove(this._pulseId);
            this._pulseId = 0;
        }
        this.button.destroy();
    }

    // ---------- preferensi (tema & bahasa) ----------

    _applyTheme() {
        const light = this._prefs.theme === 'light';
        for (const [actor, cls] of [
            [this.button, 'light'],
            [this.menu.box, 'light'],
        ]) {
            if (light)
                actor.add_style_class_name(cls);
            else
                actor.remove_style_class_name(cls);
        }
        if (this._headerThemeIcon) {
            this._headerThemeIcon.icon_name = light
                ? 'weather-clear-night-symbolic'
                : 'weather-clear-symbolic';
        }
    }

    _syncPrefs() {
        const next = readPrefs();
        const langChanged = next.lang !== this._prefs.lang;
        const themeChanged = next.theme !== this._prefs.theme;
        if (!langChanged && !themeChanged)
            return;
        this._prefs = next;
        if (themeChanged)
            this._applyTheme();
        if (langChanged)
            this._retranslate();
    }

    _retranslate() {
        const lang = this._prefs.lang;
        this._panelLabel.set_text(t(lang, 'Panel'));
        this._sectionCam.set_text(t(lang, 'KAMERA'));
        this._sectionRes.set_text(t(lang, 'RESOLUSI'));
        for (const camera of CAMERAS)
            this._cameraLabels[camera.value].set_text(t(lang, camera.label));
        this._autoItem.label?.set_text?.(t(lang, 'Mode otomatis'));
        this._langLabel.set_text(t(lang, lang === 'en' ? 'Bahasa Indonesia' : 'English'));
        this._quitLabel.set_text(t(lang, 'Keluar aplikasi'));
        this._applyTheme();
        if (this._busy) {
            this._actionLabel.set_text(t(lang, this._busyLabelId));
        } else if (this._status) {
            this._renderStatus(this._status);
        } else {
            this._actionLabel.set_text(t(lang, 'Mulai kamera'));
            this._label.set_text(t(lang, 'Kamera'));
        }
    }

    // ---------- pill di top bar ----------

    _buildPill() {
        const lang = this._prefs.lang;
        this._pill = new St.BoxLayout({
            style_class: 'hp-kamera-pill',
            x_align: Clutter.ActorAlign.CENTER,
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._icon = new St.Icon({
            icon_name: 'camera-web-symbolic',
            icon_size: 16,
            style_class: 'hp-kamera-pill-icon',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._label = new St.Label({
            text: t(lang, 'Kamera'),
            style_class: 'hp-kamera-pill-label',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._dot = new St.Widget({
            style_class: 'hp-kamera-dot',
            y_align: Clutter.ActorAlign.CENTER,
        });

        this._pill.add_child(this._icon);
        this._pill.add_child(this._label);
        this._pill.add_child(this._dot);
        this.button.add_child(this._pill);
    }

    _pulse() {
        if (this._destroyed)
            return GLib.SOURCE_REMOVE;
        const active = !!(this._status && this._status.stream &&
            this._status.stream.active);
        if (active) {
            this._pulseT += 0.17;
            const value = 0.45 + 0.55 * (0.5 + 0.5 * Math.sin(this._pulseT));
            this._dot.opacity = Math.round(255 * value);
        } else {
            this._pulseT = 0;
            this._dot.opacity = 255;
        }
        return GLib.SOURCE_CONTINUE;
    }

    // ---------- menu island ----------

    _buildMenu() {
        this.menu = new PopupMenu.PopupMenu(
            this.button, 0.5, St.Side.TOP, 0);
        this.menu.box.add_style_class_name('hp-kamera-menu');
        this.menu.connect('open-state-changed', (_menu, open) => {
            if (open)
                this._poll();
        });

        this._buildHeader();
        this._buildActionRow();
        this._buildCameraRow();
        this._buildSizeGrid();
        this._buildAutoRow();
        this._buildFooter();
    }

    _plainItem(styleClass) {
        const item = new PopupMenu.PopupBaseMenuItem({
            reactive: false,
            activate: false,
            hover: false,
            can_focus: false,
            style_class: styleClass,
        });
        item.x_expand = true;
        return item;
    }

    _buildHeader() {
        const item = this._plainItem('hp-kamera-header-item');
        const box = new St.BoxLayout({
            vertical: true,
            style_class: 'hp-kamera-header',
            x_expand: true,
        });

        const top = new St.BoxLayout({
            style_class: 'hp-kamera-header-top',
            x_expand: true,
        });
        this._headerDot = new St.Widget({
            style_class: 'hp-kamera-header-dot',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._headerTitle = new St.Label({
            text: t(this._prefs.lang, 'Menunggu HP'),
            style_class: 'hp-kamera-title',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._headerSpacer = new St.Widget({
            x_expand: true,
            y_expand: true,
        });
        this._headerBadge = new St.Label({
            text: 'OFF',
            style_class: 'hp-kamera-badge',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._headerThemeButton = new St.Button({
            style_class: 'hp-kamera-header-tool',
            can_focus: true,
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._headerThemeIcon = new St.Icon({
            icon_name: 'weather-clear-symbolic',
            style_class: 'hp-kamera-header-tool-icon',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._headerThemeButton.set_child(this._headerThemeIcon);
        this._headerThemeButton.connect('clicked', () => this._toggleTheme());

        top.add_child(this._headerDot);
        top.add_child(this._headerTitle);
        top.add_child(this._headerSpacer);
        top.add_child(this._headerThemeButton);
        top.add_child(this._headerBadge);

        this._headerSub = new St.Label({
            text: t(this._prefs.lang, 'Sambungkan HP lewat USB atau Wi-Fi'),
            style_class: 'hp-kamera-subtitle',
        });
        box.add_child(top);
        box.add_child(this._headerSub);
        item.add_child(box);
        this.menu.addMenuItem(item);
    }

    _buildActionRow() {
        const item = this._plainItem('hp-kamera-action-item');
        const row = new St.BoxLayout({
            style_class: 'hp-kamera-action-row',
            x_expand: true,
        });

        this._actionButton = new St.Button({
            style_class: 'hp-kamera-primary',
            x_expand: true,
            can_focus: true,
        });
        const actionInner = new St.BoxLayout({
            style_class: 'hp-kamera-button-inner',
            x_align: Clutter.ActorAlign.CENTER,
        });
        this._actionIcon = new St.Icon({
            icon_name: 'media-playback-start-symbolic',
            icon_size: 16,
            style_class: 'hp-kamera-button-icon',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._actionLabel = new St.Label({
            text: t(this._prefs.lang, 'Mulai kamera'),
            style_class: 'hp-kamera-button-label',
            y_align: Clutter.ActorAlign.CENTER,
        });
        actionInner.add_child(this._actionIcon);
        actionInner.add_child(this._actionLabel);
        this._actionButton.set_child(actionInner);
        this._actionButton.connect('clicked', () => this._toggleStream());

        this._panelButton = new St.Button({
            style_class: 'hp-kamera-secondary',
            can_focus: true,
        });
        const panelInner = new St.BoxLayout({
            style_class: 'hp-kamera-button-inner',
            x_align: Clutter.ActorAlign.CENTER,
        });
        panelInner.add_child(new St.Icon({
            icon_name: 'preferences-system-symbolic',
            icon_size: 16,
            style_class: 'hp-kamera-button-icon',
            y_align: Clutter.ActorAlign.CENTER,
        }));
        this._panelLabel = new St.Label({
            text: t(this._prefs.lang, 'Panel'),
            style_class: 'hp-kamera-button-label',
            y_align: Clutter.ActorAlign.CENTER,
        });
        panelInner.add_child(this._panelLabel);
        this._panelButton.set_child(panelInner);
        this._panelButton.connect('clicked', () => this._openPanel());

        row.add_child(this._actionButton);
        row.add_child(this._panelButton);
        item.add_child(row);
        this.menu.addMenuItem(item);
    }

    _sectionLabel(text) {
        const item = this._plainItem('hp-kamera-section-item');
        const label = new St.Label({
            text: t(this._prefs.lang, text),
            style_class: 'hp-kamera-section',
            x_expand: true,
        });
        item.add_child(label);
        return [item, label];
    }

    _buildCameraRow() {
        const [section, sectionLabel] = this._sectionLabel('KAMERA');
        this._sectionCam = sectionLabel;
        this.menu.addMenuItem(section);

        const item = this._plainItem('hp-kamera-control-item');
        const row = new St.BoxLayout({
            style_class: 'hp-kamera-segment-row',
            x_expand: true,
        });
        this._cameraButtons = {};
        this._cameraLabels = {};
        for (const camera of CAMERAS) {
            const button = new St.Button({
                style_class: 'hp-kamera-segment',
                x_expand: true,
                can_focus: true,
            });
            const label = new St.Label({
                text: t(this._prefs.lang, camera.label),
                style_class: 'hp-kamera-segment-label',
                x_align: Clutter.ActorAlign.CENTER,
            });
            button.set_child(label);
            button.connect('clicked', () => this._selectCamera(camera.value));
            row.add_child(button);
            this._cameraButtons[camera.value] = button;
            this._cameraLabels[camera.value] = label;
        }
        item.add_child(row);
        this.menu.addMenuItem(item);
    }

    _buildSizeGrid() {
        const [section, sectionLabel] = this._sectionLabel('RESOLUSI');
        this._sectionRes = sectionLabel;
        this.menu.addMenuItem(section);

        const item = this._plainItem('hp-kamera-control-item');
        const grid = new St.BoxLayout({
            vertical: true,
            style_class: 'hp-kamera-chip-grid',
            x_expand: true,
        });
        this._sizeButtons = {};
        for (let index = 0; index < SIZES.length; index += 2) {
            const row = new St.BoxLayout({
                style_class: 'hp-kamera-chip-row',
                x_expand: true,
            });
            for (const preset of SIZES.slice(index, index + 2)) {
                const button = new St.Button({
                    style_class: 'hp-kamera-chip',
                    x_expand: true,
                    can_focus: true,
                });
                const inner = new St.BoxLayout({
                    vertical: true,
                    style_class: 'hp-kamera-chip-inner',
                    x_expand: true,
                });
                inner.add_child(new St.Label({
                    text: preset.name,
                    style_class: 'hp-kamera-chip-title',
                }));
                inner.add_child(new St.Label({
                    text: preset.hint,
                    style_class: 'hp-kamera-chip-hint',
                }));
                button.set_child(inner);
                button.connect('clicked', () => this._selectSize(preset.value));
                row.add_child(button);
                this._sizeButtons[preset.value] = button;
            }
            grid.add_child(row);
        }
        item.add_child(grid);
        this.menu.addMenuItem(item);
    }

    _buildAutoRow() {
        this._autoItem = new PopupMenu.PopupSwitchMenuItem(
            t(this._prefs.lang, 'Mode otomatis'), false,
            {style_class: 'hp-kamera-switch'});
        this._autoItem.connect('toggled', (_item, state) => {
            if (this._updating || this._busy)
                return;
            this._generation += 1;
            this._run([this._cli, 'auto', state ? 'on' : 'off'], () => this._poll());
        });
        this.menu.addMenuItem(this._autoItem);
    }

    _buildFooter() {
        const item = this._plainItem('hp-kamera-footer-item');
        const row = new St.BoxLayout({
            style_class: 'hp-kamera-footer-row',
            x_expand: true,
        });

        const langButton = new St.Button({
            style_class: 'hp-kamera-footer-button',
            x_expand: true,
            can_focus: true,
        });
        this._langLabel = new St.Label({
            text: t(this._prefs.lang,
                this._prefs.lang === 'en' ? 'Bahasa Indonesia' : 'English'),
            style_class: 'hp-kamera-footer-label',
            x_align: Clutter.ActorAlign.CENTER,
        });
        langButton.set_child(this._langLabel);
        langButton.connect('clicked', () => this._toggleLanguage());

        const quitButton = new St.Button({
            style_class: 'hp-kamera-footer-button hp-kamera-danger',
            x_expand: true,
            can_focus: true,
        });
        this._quitLabel = new St.Label({
            text: t(this._prefs.lang, 'Keluar aplikasi'),
            style_class: 'hp-kamera-footer-label',
            x_align: Clutter.ActorAlign.CENTER,
        });
        quitButton.set_child(this._quitLabel);
        quitButton.connect('clicked', () => this._quitApp());

        row.add_child(langButton);
        row.add_child(quitButton);
        item.add_child(row);
        this.menu.addMenuItem(item);
    }

    // ---------- status ----------

    _poll() {
        this._syncHidden();
        this._onPoll?.();
        this._syncPrefs();
        if (this._destroyed || !this._cli)
            return;
        const generation = this._generation;
        this._run([this._cli, 'status', '--json'], (ok, out) => {
            if (!ok || !out || generation !== this._generation)
                return;
            try {
                this._apply(JSON.parse(out));
            } catch (error) {
                logError(error, 'HP Kamera: status bukan JSON yang valid');
            }
        });
    }

    _apply(status) {
        if (this._destroyed || this._busy || !status)
            return;
        this._status = status;
        this._activeOverride = null;
        this._renderStatus(status);
    }

    _renderStatus(status) {
        const lang = this._prefs.lang;
        const adb = status.adb || {};
        const stream = status.stream || {};
        const auto = status.auto || {};

        const active = !!stream.active;
        const connected = !!adb.connected;
        const unauthorized = !!adb.unauthorized;
        const locked = adb.locked === true;
        const model = adb.model || 'HP';
        const mode = adb.mode === 'wifi' ? 'Wi-Fi'
            : adb.mode === 'usb' ? 'USB' : '';
        const camera = stream.camera || stream.active_camera || 'depan';
        const activeCamera = stream.active_camera || camera;
        const size = stream.size || stream.active_size || '1280x720';
        const activeSize = stream.active_size || size;

        if (!this._busy) {
            this._desiredCamera = camera;
            this._desiredSize = size;
        }

        let title;
        let subtitle;
        let tone;
        let badge;

        if (active && locked) {
            title = 'Layar HP terkunci';
            subtitle = 'Buka kunci layar HP untuk melanjutkan';
            tone = 'warn';
            badge = 'KUNCI';
        } else if (active) {
            title = 'Kamera aktif';
            subtitle = `${model} · ${t(lang, activeCamera === 'belakang' ? 'Belakang' : 'Depan')} · ${activeSize}`;
            tone = 'live';
            badge = 'LIVE';
        } else if (unauthorized) {
            title = 'Izin debugging';
            subtitle = 'Ketuk Izinkan pada dialog di HP';
            tone = 'warn';
            badge = 'IZIN';
        } else if (connected) {
            title = 'HP terhubung';
            const ready = t(lang, 'siap dipakai');
            subtitle = `${model}${mode ? ` · ${mode}` : ''} · ${ready}`;
            tone = 'idle';
            badge = 'SIAP';
        } else if (auto.paused) {
            title = 'Kamera dihentikan';
            subtitle = 'Mode otomatis dijeda';
            tone = 'idle';
            badge = 'JEDA';
        } else {
            title = 'Menunggu HP';
            subtitle = 'Sambungkan HP lewat USB atau Wi-Fi';
            tone = 'off';
            badge = 'OFF';
        }

        this._headerTitle.set_text(t(lang, title));
        this._headerSub.set_text(t(lang, subtitle));
        this._headerBadge.set_text(t(lang, badge));

        setTone(this._headerDot, tone);
        setTone(this._headerBadge, tone);

        if (tone !== this._tone) {
            for (const name of TONES)
                this.button.remove_style_class_name(`is-${name}`);
            this.button.add_style_class_name(`is-${tone}`);
            this._tone = tone;
            this._bounce();
        }

        this._label.set_text(
            active && locked ? t(lang, 'Periksa')
                : active ? 'LIVE'
                    : unauthorized ? t(lang, 'Periksa')
                        : connected ? t(lang, 'Siap') : t(lang, 'Kamera'));

        if (!this._busy) {
            if (active) {
                this._actionIcon.icon_name = 'media-playback-stop-symbolic';
                this._actionLabel.set_text(t(lang, 'Hentikan kamera'));
                this._actionButton.add_style_class_name('is-stop');
            } else {
                this._actionIcon.icon_name = 'media-playback-start-symbolic';
                this._actionLabel.set_text(t(lang, 'Mulai kamera'));
                this._actionButton.remove_style_class_name('is-stop');
            }
        }

        this._renderSelection(this._currentCamera(), this._currentSize());

        this._updating = true;
        this._autoItem.setToggleState(!!auto.enabled);
        this._updating = false;
    }

    _renderSelection(camera, size) {
        for (const [value, button] of Object.entries(this._cameraButtons)) {
            if (value === camera)
                button.add_style_class_name('checked');
            else
                button.remove_style_class_name('checked');
        }
        for (const [value, button] of Object.entries(this._sizeButtons)) {
            if (value === size)
                button.add_style_class_name('checked');
            else
                button.remove_style_class_name('checked');
        }
    }

    _bounce() {
        this._pill.ease({
            scale_x: 1.06,
            scale_y: 1.06,
            duration: 110,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            onComplete: () => {
                if (this._destroyed)
                    return;
                this._pill.ease({
                    scale_x: 1.0,
                    scale_y: 1.0,
                    duration: 190,
                    mode: Clutter.AnimationMode.EASE_OUT_CUBIC,
                });
            },
        });
    }

    // ---------- aksi ----------

    _currentCamera() {
        return this._desiredCamera ||
            (this._status && this._status.stream &&
                this._status.stream.camera) || 'depan';
    }

    _currentSize() {
        return this._desiredSize ||
            (this._status && this._status.stream &&
                this._status.stream.size) || '1280x720';
    }

    _toggleStream() {
        if (this._busy || !this._cli)
            return;
        const lang = this._prefs.lang;
        const active = !!(this._status && this._status.stream &&
            this._status.stream.active);
        this._generation += 1;
        if (active) {
            this._activeOverride = false;
            this._startBusy('Menghentikan…');
            this._run([this._cli, 'stop'], () => this._finishBusy());
        } else {
            this._activeOverride = true;
            this._startBusy('Menyalakan…');
            this._run(
                [this._cli, 'start', this._currentCamera(), this._currentSize()],
                () => this._finishBusy());
        }
        this._actionLabel.set_text(t(lang, this._busyLabelId));
    }

    _selectCamera(camera) {
        if (camera === this._currentCamera())
            return;
        this._applyCameraSize(camera, this._currentSize());
    }

    _selectSize(size) {
        if (size === this._currentSize())
            return;
        this._applyCameraSize(this._currentCamera(), size);
    }

    _applyCameraSize(camera, size) {
        if (!this._cli)
            return;
        // Simpan pilihan segera agar klik resolusi berikutnya tidak memakai
        // status lama (mis. kamera belakang yang belum ter-poll lalu balik depan).
        this._desiredCamera = camera;
        this._desiredSize = size;
        this._renderSelection(camera, size);
        if (this._busy) {
            this._queued = {camera, size};
            return;
        }
        this._generation += 1;
        this._runSelection(camera, size);
    }

    _runSelection(camera, size) {
        const active = this._activeOverride !== null
            ? this._activeOverride
            : !!(this._status && this._status.stream &&
                this._status.stream.active);
        if (active) {
            // cmd_start sudah menulis last_args; preset terpisah hanya menambah
            // proses dan memperlambat ganti kamera/resolusi.
            this._startBusy('Menerapkan…');
            this._run([this._cli, 'start', camera, size], () => this._finishBusy());
        } else {
            this._startBusy('Menyimpan…');
            this._run([this._cli, 'preset', camera, size], () => this._finishBusy());
        }
    }

    _startBusy(labelId) {
        const lang = this._prefs.lang;
        this._busy = true;
        this._busyLabelId = labelId;
        this._actionLabel.set_text(t(lang, labelId));
        this._actionIcon.icon_name = 'process-working-symbolic';
        this._actionButton.reactive = false;
        this._actionButton.can_focus = false;
        this._actionButton.add_style_class_name('busy');
    }

    _finishBusy() {
        this._busy = false;
        this._busyLabelId = '';
        this._actionButton.reactive = true;
        this._actionButton.can_focus = true;
        this._actionButton.remove_style_class_name('busy');
        if (this._queued) {
            const next = this._queued;
            this._queued = null;
            this._desiredCamera = next.camera;
            this._desiredSize = next.size;
            this._renderSelection(next.camera, next.size);
            this._generation += 1;
            this._runSelection(next.camera, next.size);
            return;
        }
        this._activeOverride = null;
        // Jangan biarkan status lama menimpa pilihan kamera/resolusi yang baru
        // diterapkan; poll segera setelah ini akan mengonfirmasi status nyata.
        const desiredCamera = this._desiredCamera;
        const desiredSize = this._desiredSize;
        if (this._status)
            this._renderStatus(this._status);
        this._desiredCamera = desiredCamera;
        this._desiredSize = desiredSize;
        this._renderSelection(this._currentCamera(), this._currentSize());
        this._poll();
    }

    _toggleTheme() {
        const next = this._prefs.theme === 'light' ? 'dark' : 'light';
        writePrefs({theme: next, lang: this._prefs.lang});
        this._syncPrefs();
    }

    _toggleLanguage() {
        const next = this._prefs.lang === 'en' ? 'id' : 'en';
        writePrefs({theme: this._prefs.theme, lang: next});
        this._syncPrefs();
    }

    _syncHidden() {
        const hidden = isHidden();
        if (hidden === this._hidden)
            return;
        this._hidden = hidden;
        if (hidden)
            this.menu.close();
        this.button.visible = !hidden;
    }

    _quitApp() {
        this.menu.close();
        try {
            GLib.mkdir_with_parents(GLib.path_get_dirname(hiddenPath()), 0o755);
            GLib.file_set_contents(hiddenPath(), 'hidden\n');
        } catch (error) {
            logError(error, 'HP Kamera: gagal menulis penanda keluar');
        }
        this._hidden = true;
        this.button.visible = false;
        if (!this._app)
            return;
        this._run([this._app, '--quit'], () => {});
    }

    _openPanel() {
        this.menu.close();
        if (!this._app)
            return;
        try {
            Gio.Subprocess.new([this._app],
                Gio.SubprocessFlags.STDOUT_SILENCE |
                Gio.SubprocessFlags.STDERR_SILENCE);
        } catch (error) {
            logError(error, 'HP Kamera: gagal membuka panel kontrol');
        }
    }

    _run(argv, callback) {
        if (!argv[0]) {
            if (callback)
                callback(false, '');
            return;
        }
        try {
            const proc = Gio.Subprocess.new(argv,
                Gio.SubprocessFlags.STDOUT_PIPE |
                Gio.SubprocessFlags.STDERR_SILENCE);
            proc.communicate_utf8_async(null, null, (process, result) => {
                let out = '';
                try {
                    const reply = process.communicate_utf8_finish(result);
                    out = typeof reply[0] === 'boolean'
                        ? (reply[1] || '') : (reply[0] || '');
                } catch (error) {
                    out = '';
                }
                if (callback)
                    callback(process.get_successful(), out);
            });
        } catch (error) {
            logError(error, `HP Kamera: gagal menjalankan ${argv[0]}`);
            if (callback)
                callback(false, '');
        }
    }
}

export default class HPKameraExtension extends Extension {
    enable() {
        // Penanda heartbeat untuk aplikasi GTK: island aktif -> jangan buat
        // AppIndicator. Berkas diperbarui tiap polling; penanda basi diabaikan.
        const dir = GLib.build_filenamev([GLib.get_user_cache_dir(), 'hp-kamera']);
        GLib.mkdir_with_parents(dir, 0o755);
        this._marker = GLib.build_filenamev([dir, 'island-active']);
        this._touchMarker();

        this._island = new HPKameraIsland(() => this._touchMarker());
        Main.panel.addToStatusArea(UUID, this._island.button, 0, 'right');
    }

    _touchMarker() {
        if (!this._marker)
            return;
        try {
            GLib.file_set_contents(this._marker, 'active\n');
        } catch (error) {
            logError(error, 'HP Kamera: gagal memperbarui penanda island');
        }
    }

    disable() {
        if (this._marker) {
            try {
                Gio.File.new_for_path(this._marker).delete(null);
            } catch (error) {
                // penanda mungkin sudah hilang
            }
            this._marker = null;
        }
        this._island?.destroy();
        this._island = null;
    }
}
