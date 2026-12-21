import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import hp_kamera_ctl as ctl
import hp_kamera_prefs as prefs


def make_status(**overrides):
    status = {
        "version": "1.2.0",
        "device": {
            "path": "/dev/video10",
            "label": "HP_Kamera",
            "exists": True,
            "format": "1280/720,'YU12'",
        },
        "adb": {
            "connected": False,
            "unauthorized": False,
            "serial": "",
            "mode": "none",
            "model": "",
            "locked": None,
            "known_wifi": [],
        },
        "stream": {
            "active": False,
            "pids": [],
            "camera": "depan",
            "size": "1280x720",
        },
        "auto": {
            "service": "hp-kamera-auto.service",
            "enabled": True,
            "active": True,
            "paused": False,
        },
        "state_dir": "/tmp/hp-kamera",
        "log_file": "/tmp/hp-kamera/scrcpy.log",
    }
    for section, values in overrides.items():
        if isinstance(values, dict) and isinstance(status.get(section), dict):
            status[section].update(values)
        else:
            status[section] = values
    return status


class PresentationTests(unittest.TestCase):
    def test_mode_label(self):
        self.assertEqual(ctl.mode_label("usb"), "USB")
        self.assertEqual(ctl.mode_label("wifi"), "Wi-Fi")
        self.assertEqual(ctl.mode_label("none"), "-")
        self.assertEqual(ctl.mode_label(None), "-")

    def test_auto_status_text(self):
        self.assertEqual(ctl.auto_status_text(make_status()), "Aktif")
        self.assertEqual(
            ctl.auto_status_text(make_status(auto={"enabled": False})), "Mati"
        )
        self.assertIn(
            "dijeda",
            ctl.auto_status_text(make_status(auto={"paused": True})),
        )
        self.assertIn(
            "tidak berjalan",
            ctl.auto_status_text(make_status(auto={"active": False})),
        )

    def test_device_summary(self):
        self.assertIn("Tidak terdeteksi", ctl.device_summary(make_status()))
        self.assertIn(
            "izin",
            ctl.device_summary(make_status(adb={"unauthorized": True})),
        )
        summary = ctl.device_summary(
            make_status(
                adb={"connected": True, "model": "Infinix X6853", "serial": "1.2.3.4:5555"}
            )
        )
        self.assertIn("Infinix X6853", summary)
        self.assertIn("1.2.3.4:5555", summary)

    def test_active_state(self):
        view = ctl.derive_state(
            make_status(
                adb={"connected": True, "mode": "wifi", "model": "Infinix X6853", "locked": False},
                stream={"active": True, "camera": "depan", "size": "1280x720"},
            )
        )
        self.assertEqual(view["level"], "active")
        self.assertEqual(view["icon"], ctl.ICON_ACTIVE)
        self.assertEqual(view["title"], "Kamera aktif")
        self.assertIn("HP_Kamera", view["subtitle"])
        self.assertTrue(view["active"])
        self.assertEqual(view["mode"], "Wi-Fi")

    def test_active_but_locked_warns(self):
        view = ctl.derive_state(
            make_status(
                adb={"connected": True, "locked": True, "model": "HP"},
                stream={"active": True},
            )
        )
        self.assertEqual(view["level"], "warning")
        self.assertEqual(view["icon"], ctl.ICON_WARNING)
        self.assertEqual(view["title"], "Layar HP terkunci")

    def test_unauthorized_warns(self):
        view = ctl.derive_state(make_status(adb={"unauthorized": True}))
        self.assertEqual(view["level"], "warning")
        self.assertEqual(view["icon"], ctl.ICON_WARNING)
        self.assertIn("Izin", view["title"])

    def test_connected_idle_auto_on(self):
        view = ctl.derive_state(
            make_status(
                adb={"connected": True, "mode": "usb", "model": "Infinix X6853", "locked": False},
                auto={"enabled": True, "active": True, "paused": False},
            )
        )
        self.assertEqual(view["level"], "idle")
        self.assertEqual(view["icon"], ctl.ICON_IDLE)
        self.assertEqual(view["title"], "HP terhubung")
        self.assertIn("otomatis", view["subtitle"])

    def test_connected_idle_auto_off(self):
        view = ctl.derive_state(
            make_status(
                adb={"connected": True, "mode": "usb", "model": "HP", "locked": False},
                auto={"enabled": False, "active": False, "paused": False},
            )
        )
        self.assertIn("Mulai Kamera", view["subtitle"])

    def test_paused_state(self):
        view = ctl.derive_state(make_status(auto={"paused": True}))
        self.assertEqual(view["level"], "off")
        self.assertEqual(view["icon"], ctl.ICON_OFF)
        self.assertEqual(view["title"], "Kamera dihentikan")
        self.assertIn("dijeda", view["subtitle"])

    def test_waiting_state_auto_on(self):
        view = ctl.derive_state(make_status())
        self.assertEqual(view["level"], "off")
        self.assertEqual(view["title"], "Menunggu HP")
        self.assertIn("otomatis", view["subtitle"])

    def test_derived_defaults_when_arrays_missing(self):
        view = ctl.derive_state({})
        self.assertEqual(view["camera"], "depan")
        self.assertEqual(view["size"], "1280x720")
        self.assertEqual(view["device_path"], "-")
        self.assertEqual(view["active_camera"], "depan")
        self.assertEqual(view["active_size"], "1280x720")
        self.assertAlmostEqual(view["frame_ratio"], 16 / 9)

    def test_size_presets_and_ratio(self):
        self.assertEqual(ctl.SIZE_PRESETS["1280x720"]["name"], "720p")
        self.assertAlmostEqual(ctl.size_ratio("1280x720"), 16 / 9)
        self.assertAlmostEqual(ctl.size_ratio("640x480"), 4 / 3)
        self.assertAlmostEqual(ctl.size_ratio("1600x900"), 16 / 9)
        self.assertAlmostEqual(ctl.size_ratio("tidak-valid"), 16 / 9)
        self.assertEqual(ctl.size_preset("1280x960")["name"], "960p")
        self.assertEqual(ctl.size_preset("800x600")["name"], "800x600")

    def test_format_helpers(self):
        dims = ctl.parse_format_size("640/480,'YU12' (Planar YUV 4:2:0)")
        self.assertEqual(dims, (640, 480))
        self.assertIsNone(ctl.parse_format_size(""))
        self.assertEqual(
            ctl.format_summary("640/480,'YU12' (Planar YUV 4:2:0)"), "640×480 · YU12"
        )
        self.assertEqual(ctl.format_summary("-"), "tidak diketahui")
        self.assertEqual(ctl.format_summary("aneh"), "aneh")

    def test_state_key_and_camera_labels(self):
        self.assertEqual(ctl.state_key({"active": True, "connected": True}), "active")
        self.assertEqual(ctl.state_key({"unauthorized": True}), "unauthorized")
        self.assertEqual(ctl.state_key({"connected": True, "locked": True}), "locked")
        self.assertEqual(ctl.state_key({"connected": True}), "idle")
        self.assertEqual(ctl.state_key({"paused": True}), "paused")
        self.assertEqual(ctl.state_key({}), "waiting")
        self.assertEqual(ctl.camera_label("depan"), "Depan (selfie)")
        self.assertEqual(ctl.camera_label("belakang", short=True), "Belakang")

    def test_derive_state_uses_active_stream_and_format_ratio(self):
        view = ctl.derive_state(
            make_status(
                adb={"connected": True, "mode": "wifi", "model": "M2010J19CG", "locked": False},
                stream={
                    "active": True,
                    "camera": "depan",
                    "size": "1280x720",
                    "active_camera": "belakang",
                    "active_size": "640x480",
                },
                device={"format": "640/480,'YUYV' (YUYV 4:2:2)"},
            )
        )
        self.assertEqual(view["active_camera"], "belakang")
        self.assertEqual(view["active_size"], "640x480")
        self.assertAlmostEqual(view["frame_ratio"], 4 / 3)


class PrefsTests(unittest.TestCase):
    def test_defaults_when_missing_or_corrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prefs.json"
            self.assertEqual(prefs.load_prefs(path), {"theme": "dark", "lang": "id"})
            path.write_text("bukan json")
            self.assertEqual(prefs.load_prefs(path), {"theme": "dark", "lang": "id"})
            path.write_text(json.dumps({"theme": "neon", "lang": "fr"}))
            self.assertEqual(prefs.load_prefs(path), {"theme": "dark", "lang": "id"})

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "prefs.json"
            saved = prefs.save_prefs(theme="light", lang="en", path=path)
            self.assertEqual(saved, {"theme": "light", "lang": "en"})
            self.assertEqual(prefs.load_prefs(path), {"theme": "light", "lang": "en"})
            # Simpan satu field saja mempertahankan field lain.
            prefs.save_prefs(theme="dark", path=path)
            self.assertEqual(prefs.load_prefs(path), {"theme": "dark", "lang": "en"})
            # Nilai tak dikenal diabaikan.
            prefs.save_prefs(theme="ungu", lang="xx", path=path)
            self.assertEqual(prefs.load_prefs(path), {"theme": "dark", "lang": "en"})

    def test_prefs_path_under_home_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"HOME": tmp, "XDG_CONFIG_HOME": "/lain"}):
                self.assertEqual(
                    prefs.prefs_path(),
                    Path(tmp) / ".config" / "hp-kamera" / "prefs.json",
                )

    def test_translate_id_passthrough_and_en(self):
        self.assertEqual(prefs.translate("id", "Kamera aktif"), "Kamera aktif")
        self.assertEqual(prefs.translate("id", "Halo {nama}", nama="A"), "Halo A")
        self.assertEqual(prefs.translate("en", "Kamera aktif"), "Camera active")
        self.assertEqual(
            prefs.translate("en", "{model} via {mode} — kamera akan aktif otomatis.",
                            model="HP", mode="USB"),
            "HP via USB — camera starts automatically.",
        )
        # Teks tanpa terjemahan tetap utuh; placeholder hilang tidak error.
        self.assertEqual(prefs.translate("en", "Teks baru"), "Teks baru")
        self.assertEqual(prefs.translate("en", "{model} via {mode}"), "{model} via {mode}")


class EnglishPresentationTests(unittest.TestCase):
    def test_derive_state_english(self):
        view = ctl.derive_state(
            make_status(
                adb={"connected": True, "mode": "wifi", "model": "POCO", "locked": False},
                stream={"active": True, "camera": "belakang", "active_camera": "belakang"},
            ),
            lang="en",
        )
        self.assertEqual(view["title"], "Camera active")
        self.assertIn("choose 'HP_Kamera'", view["subtitle"])
        waiting = ctl.derive_state({}, lang="en")
        self.assertEqual(waiting["title"], "Waiting for phone")
        self.assertIn("Connect your phone", waiting["subtitle"])
        locked = ctl.derive_state(make_status(adb={"connected": True, "locked": True}), lang="en")
        self.assertEqual(locked["title"], "Phone screen locked")

    def test_helper_labels_english(self):
        self.assertEqual(ctl.camera_label("depan", lang="en"), "Front (selfie)")
        self.assertEqual(ctl.camera_label("belakang", short=True, lang="en"), "Back")
        self.assertEqual(ctl.format_summary("-", lang="en"), "unknown")
        self.assertEqual(ctl.auto_status_text(make_status(auto={"enabled": False}), lang="en"), "Off")
        self.assertEqual(
            ctl.auto_status_text(make_status(auto={"paused": True}), lang="en"),
            "On — paused (camera stopped)",
        )
        self.assertEqual(ctl.device_summary(make_status(), lang="en"), "Not detected")
        self.assertEqual(
            ctl.device_summary(make_status(adb={"unauthorized": True}), lang="en"),
            "Connected, waiting for debugging permission",
        )

    def test_translation_dictionary_values_are_nonempty(self):
        for key, value in prefs.EN.items():
            self.assertTrue(key.strip(), key)
            self.assertTrue(value.strip(), key)


class FakeController(ctl.BackendController):
    def __init__(self, status=None, fail=None):
        super().__init__(binary="/bin/true")
        self.calls = []
        self._status = status
        self._fail = fail

    def _run(self, args, timeout=30):
        self.calls.append((list(args), timeout))
        if self._fail:
            raise ctl.BackendError(self._fail)
        return json.dumps(self._status or make_status())


class ControllerTests(unittest.TestCase):
    def test_status_command_and_parse(self):
        fake = FakeController(make_status(stream={"active": True}))
        status = fake.get_status()
        self.assertEqual(fake.calls[0][0], ["status", "--json"])
        self.assertTrue(status["stream"]["active"])

    def test_start_builds_args(self):
        fake = FakeController()
        fake.start("belakang", "640x480")
        self.assertEqual(fake.calls[0][0], ["start", "belakang", "640x480"])
        fake.start()
        self.assertEqual(fake.calls[1][0], ["start"])

    def test_actions_build_args(self):
        fake = FakeController()
        fake.stop()
        fake.preset("depan", "1280x960")
        fake.set_auto(True)
        fake.set_auto(False)
        self.assertEqual(
            [call[0] for call in fake.calls],
            [
                ["stop"],
                ["preset", "depan", "1280x960"],
                ["auto", "on"],
                ["auto", "off"],
            ],
        )

    def test_invalid_json_raises(self):
        class Bad(ctl.BackendController):
            def _run(self, args, timeout=30):
                return "not json"

        with self.assertRaises(ctl.BackendError):
            Bad(binary="/bin/true").get_status()

    def test_run_failure_and_missing_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "fail.sh"
            script.write_text("#!/bin/sh\necho 'hp-kamera: gagal total' >&2\nexit 2\n")
            script.chmod(script.stat().st_mode | stat.S_IXUSR)
            ctrl = ctl.BackendController(binary=str(script))
            with self.assertRaises(ctl.BackendError) as ctx:
                ctrl.stop()
            self.assertIn("gagal total", str(ctx.exception))

            ctrl = ctl.BackendController(binary=str(Path(tmp) / "missing"))
            with self.assertRaises(ctl.BackendError):
                ctrl.stop()

    def test_timeout_raises_backend_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "slow.sh"
            script.write_text("#!/bin/sh\nsleep 5\n")
            script.chmod(script.stat().st_mode | stat.S_IXUSR)
            ctrl = ctl.BackendController(binary=str(script))
            with self.assertRaises(ctl.BackendError) as ctx:
                ctrl._run(["stop"], timeout=0.2)
            self.assertIn("terlalu lama", str(ctx.exception))


class AutostartTests(unittest.TestCase):
    def test_autostart_toggle(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"HOME": tmp, "PATH": os.environ.get("PATH", "")}
            with mock.patch.dict(os.environ, env, clear=False):
                self.assertFalse(ctl.autostart_enabled())
                ctl.set_autostart(True)
                path = ctl.autostart_path()
                self.assertTrue(path.exists())
                self.assertTrue(ctl.autostart_enabled())
                text = path.read_text()
                self.assertIn("X-GNOME-Autostart-enabled=true", text)
                self.assertIn("--tray", text)
                self.assertIn("Name=HP Kamera (Panel)", text)
                ctl.set_autostart(False)
                self.assertFalse(path.exists())
                self.assertFalse(ctl.autostart_enabled())

    def test_disabled_flag_reads_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"HOME": tmp, "PATH": os.environ.get("PATH", "")}
            with mock.patch.dict(os.environ, env, clear=False):
                path = ctl.autostart_path()
                path.parent.mkdir(parents=True)
                path.write_text(
                    "[Desktop Entry]\nX-GNOME-Autostart-enabled=false\n"
                )
                self.assertFalse(ctl.autostart_enabled())


class IslandHiddenMarkerTests(unittest.TestCase):
    def test_hidden_marker_set_and_cleared(self):
        import hp_kamera_app as app

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(app.GLib, "get_user_cache_dir", return_value=tmp):
                marker = Path(tmp) / "hp-kamera" / "island-hidden"
                app._set_island_hidden(True)
                self.assertTrue(marker.exists())
                app._set_island_hidden(False)
                self.assertFalse(marker.exists())
                app._set_island_hidden(False)
                self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
