"""Desktop tests for the parts of Digibound that do not need Android."""
import os
import struct
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from appcloner.axml import StringPool, rewrite_manifest, _split_chunks, CHUNK_POOL, UnsupportedManifest
from appcloner.repack import repack_with_manifest
from splitmanager import classify, bundle_apks, extract_bundle, universal_possible
from utils import copy_file, safe_filename, human_size, CancelToken, Cancelled


def build_axml(strings, elements, utf8=False):
    """Build a minimal binary manifest. elements: list of (element_name, [(attr, value)])."""
    pool = StringPool.__new__(StringPool)
    pool.header_size, pool.flags, pool.utf8 = 28, 0x100 if utf8 else 0, utf8
    pool.style_count, pool.style_offsets, pool.styles = 0, b"", b""
    pool.strings = list(strings)
    body = b""
    for element, attrs in elements:
        n = pool.intern(element)
        packed = b""
        for attr, value in attrs:
            a, v = pool.intern(attr), pool.intern(value)
            packed += struct.pack("<IIIHBBI", 0xFFFFFFFF, a, v, 8, 0, 0x03, v)
        size = 36 + len(packed)
        body += struct.pack("<HHIII", 0x0102, 16, size, 1, 0xFFFFFFFF)
        body += struct.pack("<IIHHHHHH", 0xFFFFFFFF, n, 20, 20, len(attrs), 0, 0, 0) + packed
    chunk_pool = pool.build()
    payload = chunk_pool + body
    return struct.pack("<HHI", 0x0003, 8, 8 + len(payload)) + payload


def read_attrs(data):
    chunks = _split_chunks(data)
    pool = StringPool(bytes(next(c[1] for c in chunks if c[0] == CHUNK_POOL)))
    result = []
    for ctype, chunk in chunks:
        if ctype != 0x0102:
            continue
        name_index, start, size, count = struct.unpack_from("<IHHH", chunk, 20)
        attrs = {}
        for i in range(count):
            base = 16 + start + i * size
            _ns, a, raw, *_ = struct.unpack_from("<IIIHBBI", chunk, base)
            attrs[pool.strings[a]] = pool.strings[raw]
        result.append((pool.strings[name_index], attrs))
    return result


class AxmlTests(unittest.TestCase):
    def manifest(self, utf8):
        return build_axml([], [
            ("manifest", [("package", "com.old.app")]),
            ("uses-permission", [("name", "com.old.app.permission.PUSH")]),
            ("uses-permission", [("name", "android.permission.INTERNET")]),
            ("application", [("name", ".App")]),
            ("activity", [("name", "com.old.app.Main")]),
            ("activity", [("name", "Settings")]),
            ("provider", [("name", ".Files"), ("authorities", "com.old.app.files;com.other.share")]),
        ], utf8)

    def check(self, utf8):
        out = rewrite_manifest(self.manifest(utf8), "com.old.app", "com.old.app.dgb1", "dgb1")
        parsed = read_attrs(out)
        self.assertEqual(parsed[0][1]["package"], "com.old.app.dgb1")
        self.assertEqual(parsed[1][1]["name"], "com.old.app.dgb1.permission.PUSH")
        self.assertEqual(parsed[2][1]["name"], "android.permission.INTERNET")
        self.assertEqual(parsed[3][1]["name"], "com.old.app.App")        # relative class qualified
        self.assertEqual(parsed[4][1]["name"], "com.old.app.Main")       # class names stay on the old package
        self.assertEqual(parsed[5][1]["name"], "com.old.app.Settings")
        self.assertEqual(parsed[6][1]["name"], "com.old.app.Files")
        self.assertEqual(parsed[6][1]["authorities"], "com.old.app.dgb1.files;com.other.share.dgb1")
        total = struct.unpack_from("<I", out, 4)[0]
        self.assertEqual(total, len(out))

    def test_utf16(self):
        self.check(False)

    def test_utf8(self):
        self.check(True)

    def test_shared_user_id_refused(self):
        data = build_axml([], [("manifest", [("package", "a.b"), ("sharedUserId", "android.uid.system")])])
        with self.assertRaises(UnsupportedManifest):
            rewrite_manifest(data, "a.b", "a.b.dgb1")


class RepackTests(unittest.TestCase):
    def test_alignment_and_signature_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = os.path.join(tmp, "in.apk"), os.path.join(tmp, "out.apk")
            with zipfile.ZipFile(src, "w") as z:
                z.writestr("AndroidManifest.xml", b"old")
                z.writestr("META-INF/CERT.RSA", b"sig")
                z.writestr("META-INF/MANIFEST.MF", b"mf")
                z.writestr("assets/readme.txt", b"hello" * 100, zipfile.ZIP_DEFLATED)
                z.writestr("resources.arsc", b"x" * 1001, zipfile.ZIP_STORED)
                z.writestr("lib/arm64-v8a/libx.so", b"y" * 77, zipfile.ZIP_STORED)
            repack_with_manifest(src, dst, b"new-manifest")
            with zipfile.ZipFile(dst) as z:
                names = z.namelist()
                self.assertNotIn("META-INF/CERT.RSA", names)
                self.assertNotIn("META-INF/MANIFEST.MF", names)
                self.assertEqual(z.read("AndroidManifest.xml"), b"new-manifest")
                self.assertEqual(z.read("assets/readme.txt"), b"hello" * 100)
                self.assertEqual(z.read("lib/arm64-v8a/libx.so"), b"y" * 77)
                self.assertIsNone(z.testzip())
                for info in z.infolist():
                    if info.compress_type == zipfile.ZIP_STORED and info.filename != "AndroidManifest.xml":
                        align = 4096 if info.filename.endswith(".so") else 4
                        data_offset = info.header_offset + 30 + len(info.filename) + len(info.extra)
                        self.assertEqual(data_offset % align, 0, info.filename)


class SplitTests(unittest.TestCase):
    def test_classify_bundle_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            names = ["base.apk", "split_config.arm64_v8a.apk", "split_config.xxhdpi.apk",
                     "split_config.pt.apk", "split_feature_video.apk"]
            paths = []
            for n in names:
                p = os.path.join(tmp, n)
                with zipfile.ZipFile(p, "w") as z:
                    z.writestr("AndroidManifest.xml", b"m")
                paths.append(p)
            s = classify(paths)
            self.assertEqual([x.kind for x in s.splits], ["abi", "density", "language", "feature"])
            self.assertFalse(universal_possible(s)[0])
            self.assertTrue(universal_possible(classify(paths[:1]))[0])
            bundle = os.path.join(tmp, "x.apks")
            bundle_apks(s, bundle, {"package": "a.b"})
            out = extract_bundle(bundle, os.path.join(tmp, "out"))
            self.assertEqual(len(out), 5)


class UtilTests(unittest.TestCase):
    def test_helpers(self):
        self.assertEqual(safe_filename("Rôblox: Test/1"), "Roblox Test 1")
        self.assertEqual(human_size(1536), "1.5 KB")
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = os.path.join(tmp, "a"), os.path.join(tmp, "b")
            open(src, "wb").write(os.urandom(3 * 1024 * 1024 + 5))
            seen = []
            copy_file(src, dst, lambda f, m: seen.append(f))
            self.assertEqual(open(src, "rb").read(), open(dst, "rb").read())
            self.assertAlmostEqual(seen[-1], 1.0)
            token = CancelToken()
            token.cancel()
            with self.assertRaises(Cancelled):
                copy_file(src, os.path.join(tmp, "c"), cancel=token)
            self.assertFalse(os.path.exists(os.path.join(tmp, "c")))


if __name__ == "__main__":
    unittest.main()
