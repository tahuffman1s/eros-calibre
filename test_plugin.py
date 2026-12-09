#!/usr/bin/env python3
# Offline test of the eros calibre device plugin: builds the zip, checks its structure, and
# imports the driver with a stub of the few calibre modules it uses. With a real calibre on
# the host (calibre-debug) it also loads the plugin there, in a throw-away config folder.
#   python3 -I tools/calibre-plugin/test_plugin.py
# License: GPL-3.0-or-later
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))


def rb(path):
    with open(path, "rb") as f:
        return f.read()


def stub_calibre():
    """Minimal calibre: USBMS with the attributes and hooks the plugin touches."""
    calibre = types.ModuleType("calibre")
    calibre.fsync = lambda f: f.flush()
    devices = types.ModuleType("calibre.devices")
    usbms = types.ModuleType("calibre.devices.usbms")
    driver = types.ModuleType("calibre.devices.usbms.driver")

    class USBMS:
        synced = None

        def normalize_path(self, p):
            return p

        def sync_booklists(self, booklists, end_session=True):
            USBMS.synced = booklists

    driver.USBMS = USBMS
    mods = {"calibre": calibre, "calibre.devices": devices, "calibre.devices.usbms": usbms, "calibre.devices.usbms.driver": driver}
    sys.modules.update(mods)
    return mods


def load_plugin():
    import importlib.util

    stub_calibre()
    spec = importlib.util.spec_from_file_location("eros_plugin_under_test", os.path.join(HERE, "__init__.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        out = subprocess.run(["sh", os.path.join(HERE, "build.sh"), cls.tmp], check=True, capture_output=True, text=True).stdout
        cls.zip = out.strip().splitlines()[-1]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_compiles(self):
        py_compile.compile(os.path.join(HERE, "__init__.py"), cfile=os.path.join(self.tmp, "x.pyc"), doraise=True)

    def test_zip_structure(self):
        self.assertTrue(os.path.basename(self.zip).startswith("eros-ereader-1."))
        with zipfile.ZipFile(self.zip) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(sorted(z.namelist()), ["__init__.py", "plugin-import-name-eros_ereader.txt"])
            self.assertEqual(z.read("__init__.py"), rb(os.path.join(HERE, "__init__.py")))

    def test_zip_is_reproducible(self):
        again = tempfile.mkdtemp()
        try:
            p = subprocess.run(["sh", os.path.join(HERE, "build.sh"), again], check=True, capture_output=True, text=True).stdout.strip()
            self.assertEqual(rb(p), rb(self.zip))
        finally:
            shutil.rmtree(again, ignore_errors=True)


class Driver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_plugin()
        cls.d = cls.mod.EROS

    def test_ids(self):
        d = self.d
        self.assertEqual((d.VENDOR_ID, d.PRODUCT_ID, d.BCD), ([0x1D6B], [0x0104], [0x0200]))
        # 0x0100 is the Bookeen Diva HD driver's.
        self.assertNotIn(0x0100, d.BCD)

    def test_names_and_layout(self):
        d = self.d
        self.assertEqual(d.VENDOR_NAME, "EROS")
        self.assertEqual(d.WINDOWS_MAIN_MEM, "E-READER")
        self.assertEqual(d.WINDOWS_CARD_A_MEM, "E-READER")
        self.assertEqual(d.EBOOK_DIR_MAIN, "")
        self.assertTrue(d.SUPPORTS_SUB_DIRS)
        self.assertEqual(d.version, (1, 0, 0))
        self.assertIn("linux", d.supported_platforms)

    def test_formats(self):
        f = self.d.FORMATS
        self.assertEqual(f[0], "epub")
        self.assertEqual(len(f), len(set(f)))
        # Every format is one Rosie's library lists (rosie-reader supported_extensions).
        rosie = {"epub", "pdf", "cbz", "cbr", "mobi", "azw", "azw3", "prc", "fb2", "fbz", "txt", "html", "htm", "xhtml", "docx", "odt", "rtf", "djvu", "djv"}
        self.assertTrue(set(f) <= rosie, set(f) - rosie)

    def test_can_handle(self):
        ch = self.d.can_handle
        self.assertTrue(ch((0x1D6B, 0x0104, 0x0200, "eros", "eros e-reader", "eros12345678")))
        self.assertTrue(ch((0x1D6B, 0x0104, 0x0200, "", "", "")))  # no strings known (Windows)
        self.assertTrue(ch((0x1D6B, 0x0104, 0x0200, None, None, None)))
        self.assertFalse(ch((0x1D6B, 0x0104, 0x0200, "Bookeen", "Diva HD", "x")))
        self.assertFalse(ch((0x1D6B, 0x0104, 0x0200, "eros", "other gadget", "x")))
        self.assertFalse(ch((0x1D6B, 0x0104, 0x0200, "Linux Foundation", "eros e-reader", "x")))

    def test_hidden_files_skipped(self):
        d = self.d()
        self.assertTrue(d.is_allowed_book_file("a.epub", "/mnt/x/Shelf", "/mnt/x/"))
        self.assertTrue(d.is_allowed_book_file("a.epub", "/mnt/x", "/mnt/x/"))
        self.assertFalse(d.is_allowed_book_file("a.epub", "/mnt/x/.trash", "/mnt/x/"))
        self.assertFalse(d.is_allowed_book_file(".a.epub", "/mnt/x", "/mnt/x/"))

    def test_upload_cover_writes_sidecar(self):
        d = self.d()
        with tempfile.TemporaryDirectory() as t:
            md = types.SimpleNamespace(thumbnail=(360, 540, b"\xff\xd8jpeg"))
            d.upload_cover(t, "Title - Ann", md, os.path.join(t, "Title - Ann.epub"))
            self.assertEqual(rb(os.path.join(t, "Title - Ann.jpg")), b"\xff\xd8jpeg")
            d.upload_cover(t, "None", types.SimpleNamespace(thumbnail=None), "")
            self.assertFalse(os.path.exists(os.path.join(t, "None.jpg")))

    def test_sync_drops_thumbnails(self):
        a = types.SimpleNamespace(thumbnail=(1, 2, b"x"))
        self.d().sync_booklists([[a], None, []])
        self.assertIsNone(a.thumbnail)
        self.assertEqual(len(sys.modules["calibre.devices.usbms.driver"].USBMS.synced), 3)


@unittest.skipUnless(shutil.which("calibre-debug"), "no calibre on this host")
class RealCalibre(unittest.TestCase):
    def test_loads_and_matches(self):
        """Loads the built zip as calibre would, in a throw-away config folder (never the user's)."""
        tmp = tempfile.mkdtemp()
        try:
            z = subprocess.run(["sh", os.path.join(HERE, "build.sh"), tmp], check=True, capture_output=True, text=True).stdout.strip()
            code = (
                "import sys\n"
                "from calibre.customize.ui import add_plugin, initialized_plugins, is_disabled\n"
                "p = add_plugin(sys.argv[1])\n"
                "d = p.__class__\n"
                "assert d.VENDOR_ID == [0x1d6b] and d.BCD == [0x0200]\n"
                "from calibre.devices.scanner import USBDevice\n"
                "ok, dev = p.is_usb_connected([USBDevice(0x1d6b, 0x0104, 0x0200, 'eros', 'eros e-reader', 'eros1')])\n"
                "assert ok\n"
                "ok, dev = p.is_usb_connected([USBDevice(0x1d6b, 0x0104, 0x0100, 'Bookeen', 'Diva HD', 'x')])\n"
                "assert not ok\n"
                "print('OK')\n"
            )
            env = dict(os.environ, CALIBRE_CONFIG_DIRECTORY=os.path.join(tmp, "cfg"), CALIBRE_CACHE_DIRECTORY=os.path.join(tmp, "cache"))
            r = subprocess.run(["calibre-debug", "-c", code, z], env=env, capture_output=True, text=True)
            self.assertIn("OK", r.stdout, r.stdout + r.stderr)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
