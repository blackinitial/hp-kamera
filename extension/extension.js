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

function cameraLabel(value) {
    return value === 'belakang' ? 'Belakang' : 'Depan';
}

class HPKameraIsland {
    constructor(onPoll = null) {
        this._cli = findProgram('hp-kamera');
        this._app = findProgram('hp-kamera-app');
        this._onPoll = onPoll;

        this._status = null;
        this._tone = '';
        this._busy = false;
        this._updating = false;
        this._destroyed = false;
        this._pulseT = 0;
        this._pollId = 0;
        this._pulseId = 0;

        this.button = new PanelMenu.Button(0.5, 'HP Kamera', true);
        this.button.add_style_class_name('hp-kamera-panel');

        this._buildPill();
        this._buildMenu();
        this.button.setMenu(this.menu);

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

    // ---------- pill di top bar ----------

    _buildPill() {
        this._pill = new St.BoxLayout({
            style_class: 'hp-kamera-pill',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._icon = new St.Icon({
            icon_name: 'camera-web-symbolic',
            icon_size: 16,
            style_class: 'hp-kamera-pill-icon',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._label = new St.Label({
            text: 'Kamera',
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
            text: 'Menunggu HP',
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
        top.add_child(this._headerDot);
        top.add_child(this._headerTitle);
        top.add_child(this._headerSpacer);
        top.add_child(this._headerBadge);

        this._headerSub = new St.Label({
            text: 'Sambungkan HP lewat USB atau Wi-Fi',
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
            text: 'Mulai kamera',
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
        panelInner.add_child(new St.Label({
            text: 'Panel',
            style_class: 'hp-kamera-button-label',
            y_align: Clutter.ActorAlign.CENTER,
        }));
        this._panelButton.set_child(panelInner);
        this._panelButton.connect('clicked', () => this._openPanel());

        row.add_child(this._actionButton);
        row.add_child(this._panelButton);
        item.add_child(row);
        this.menu.addMenuItem(item);
    }

    _sectionLabel(text) {
        const item = this._plainItem('hp-kamera-section-item');
        item.add_child(new St.Label({
            text,
            style_class: 'hp-kamera-section',
            x_expand: true,
        }));
        return item;
    }

    _buildCameraRow() {
        this.menu.addMenuItem(this._sectionLabel('KAMERA'));

        const item = this._plainItem('hp-kamera-control-item');
        const row = new St.BoxLayout({
            style_class: 'hp-kamera-segment-row',
            x_expand: true,
        });
        this._cameraButtons = {};
        for (const camera of CAMERAS) {
            const button = new St.Button({
                style_class: 'hp-kamera-segment',
                x_expand: true,
                can_focus: true,
            });
            button.set_child(new St.Label({
                text: camera.label,
                style_class: 'hp-kamera-segment-label',
                x_align: Clutter.ActorAlign.CENTER,
            }));
            button.connect('clicked', () => this._selectCamera(camera.value));
            row.add_child(button);
            this._cameraButtons[camera.value] = button;
        }
        item.add_child(row);
        this.menu.addMenuItem(item);
    }

    _buildSizeGrid() {
        this.menu.addMenuItem(this._sectionLabel('RESOLUSI'));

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
            'Mode otomatis', false, {style_class: 'hp-kamera-switch'});
        this._autoItem.connect('toggled', (_item, state) => {
            if (this._updating || this._busy)
                return;
            this._run([this._cli, 'auto', state ? 'on' : 'off'], () => this._poll());
        });
        this.menu.addMenuItem(this._autoItem);
    }

    // ---------- status ----------

    _poll() {
        this._onPoll?.();
        if (this._destroyed || !this._cli)
            return;
        this._run([this._cli, 'status', '--json'], (ok, out) => {
            if (!ok || !out)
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
            subtitle = `${model} · ${cameraLabel(activeCamera)} · ${activeSize}`;
            tone = 'live';
            badge = 'LIVE';
        } else if (unauthorized) {
            title = 'Izin debugging';
            subtitle = 'Ketuk Izinkan pada dialog di HP';
            tone = 'warn';
            badge = 'IZIN';
        } else if (connected) {
            title = 'HP terhubung';
            subtitle = `${model}${mode ? ` · ${mode}` : ''} · siap dipakai`;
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

        this._status = status;
        this._headerTitle.set_text(title);
        this._headerSub.set_text(subtitle);
        this._headerBadge.set_text(badge);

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
            active && locked ? 'Periksa'
                : active ? 'LIVE'
                    : unauthorized ? 'Periksa'
                        : connected ? 'Siap' : 'Kamera');

        if (active) {
            this._actionIcon.icon_name = 'media-playback-stop-symbolic';
            this._actionLabel.set_text('Hentikan kamera');
            this._actionButton.add_style_class_name('is-stop');
        } else {
            this._actionIcon.icon_name = 'media-playback-start-symbolic';
            this._actionLabel.set_text('Mulai kamera');
            this._actionButton.remove_style_class_name('is-stop');
        }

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

        this._updating = true;
        this._autoItem.setToggleState(!!auto.enabled);
        this._updating = false;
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
        return (this._status && this._status.stream &&
            this._status.stream.camera) || 'depan';
    }

    _currentSize() {
        return (this._status && this._status.stream &&
            this._status.stream.size) || '1280x720';
    }

    _toggleStream() {
        if (this._busy || !this._cli)
            return;
        const active = !!(this._status && this._status.stream &&
            this._status.stream.active);
        if (active) {
            this._startBusy('Menghentikan…');
            this._run([this._cli, 'stop'], () => this._finishBusy());
        } else {
            this._startBusy('Menyalakan…');
            this._run(
                [this._cli, 'start', this._currentCamera(), this._currentSize()],
                () => this._finishBusy());
        }
    }

    _selectCamera(camera) {
        if (this._busy || camera === this._currentCamera())
            return;
        this._applyCameraSize(camera, this._currentSize());
    }

    _selectSize(size) {
        if (this._busy || size === this._currentSize())
            return;
        this._applyCameraSize(this._currentCamera(), size);
    }

    _applyCameraSize(camera, size) {
        if (this._busy || !this._cli)
            return;
        const active = !!(this._status && this._status.stream &&
            this._status.stream.active);
        this._startBusy(active ? 'Menerapkan…' : 'Menyimpan…');
        this._run([this._cli, 'preset', camera, size], ok => {
            if (!ok || !active) {
                this._finishBusy();
                return;
            }
            this._run([this._cli, 'start', camera, size],
                () => this._finishBusy());
        });
    }

    _startBusy(label) {
        this._busy = true;
        this._actionLabel.set_text(label);
        this._actionIcon.icon_name = 'process-working-symbolic';
        this._actionButton.reactive = false;
        this._actionButton.can_focus = false;
        this._actionButton.add_style_class_name('busy');
    }

    _finishBusy() {
        this._busy = false;
        this._actionButton.reactive = true;
        this._actionButton.can_focus = true;
        this._actionButton.remove_style_class_name('busy');
        this._poll();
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
