import ast
import importlib.machinery
import importlib.util
import os
import pickle
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG_ROOT = os.path.join(REPO_ROOT, "open-fprintd-eh575")
if PKG_ROOT not in sys.path:
    sys.path.insert(0, PKG_ROOT)

from egis_driver import fingerprint_matcher as fm


def _load_script(path, name):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def _make_fake_cv2():
    """Minimal deterministic cv2 stub so matcher logic tests run without OpenCV."""
    fake = types.ModuleType("cv2")
    fake.NORM_MINMAX = 32
    fake.RANSAC = 8

    class KeyPoint:
        def __init__(self, x, y, size=1.0, angle=0.0, response=0.5, octave=0, class_id=-1):
            self.pt = (float(x), float(y))
            self.size = float(size)
            self.angle = float(angle)
            self.response = float(response)
            self.octave = int(octave)
            self.class_id = int(class_id)

    class DMatch:
        def __init__(self, queryIdx, trainIdx, imgIdx, distance):
            self.queryIdx = queryIdx
            self.trainIdx = trainIdx
            self.imgIdx = imgIdx
            self.distance = float(distance)

    class FakeSIFT:
        def detectAndCompute(self, img, mask):
            # Derive deterministic descriptors keyed by the first pixel value
            seed = int(img.flat[0])
            rng = np.random.default_rng(seed)
            n = 24
            kp = [
                KeyPoint(x=float(i * 3), y=float(i * 2), size=4.0, angle=15.0,
                         response=0.9, octave=0x00FF0100 + i, class_id=0)
                for i in range(n)
            ]
            des = rng.uniform(0.0, 100.0, size=(n, 128)).astype(np.float32)
            return kp, des

    class FakeFlann:
        def __init__(self, index_params, search_params):
            self._train = None

        def add(self, des_list):
            self._train = np.vstack(des_list)

        def train(self):
            pass

        def clear(self):
            self._train = None

        def knnMatch(self, query, k=2):
            dists = np.linalg.norm(
                query[:, None, :] - self._train[None, :, :], axis=2
            )
            results = []
            for qi in range(query.shape[0]):
                order = np.argsort(dists[qi])[:k]
                results.append([DMatch(qi, int(ti), 0, float(dists[qi, ti])) for ti in order])
            return results

    fake.KeyPoint = KeyPoint
    fake.DMatch = DMatch
    fake.SIFT_create = lambda: FakeSIFT()
    fake.FlannBasedMatcher = FakeFlann
    fake.normalize = lambda arr, *a, **kw: arr
    fake.equalizeHist = lambda arr: arr
    fake.GaussianBlur = lambda arr, *a, **kw: arr

    def find_homography(src, dst, method, thresh):
        mask = np.ones((len(src), 1), dtype=np.uint8)
        return np.eye(3, dtype=np.float64), mask

    fake.findHomography = find_homography
    return fake


class SecurityPolicyTests(unittest.TestCase):
    def test_dbus_policy_blocks_non_root(self):
        conf = os.path.join(PKG_ROOT, "io.github.uunicorn.Fprint.Device.Egis.conf")
        root = ET.parse(conf).getroot()
        policies = root.findall("policy")
        self.assertGreaterEqual(len(policies), 2)

        default_policies = [p for p in policies if p.get("context") == "default"]
        root_policies = [p for p in policies if p.get("user") == "root"]
        self.assertEqual(len(default_policies), 1)
        self.assertEqual(len(root_policies), 1)

        # Default policy must not allow anything and must deny send_destination.
        self.assertEqual(default_policies[0].findall("allow"), [])
        denies = {d.get("send_destination") for d in default_policies[0].findall("deny")}
        self.assertIn("io.github.uunicorn.Fprint.Device.Egis", denies)

        # Root policy must come after default policy so last-match-wins grants root.
        self.assertLess(policies.index(default_policies[0]), policies.index(root_policies[0]))

    def test_udev_rule_root_only(self):
        with open(os.path.join(PKG_ROOT, "70-egis-eh575.rules"), encoding="utf-8") as f:
            rules = f.read()
        self.assertIn('MODE="0600"', rules)
        self.assertNotIn("0660", rules)
        self.assertNotIn('GROUP="input"', rules)

    def test_bridge_methods_require_root_sender(self):
        with open(os.path.join(PKG_ROOT, "bin", "egis-bridge"), encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
        bridge_cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "EgisBridge")
        dbus_methods = []
        for node in bridge_cls.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and getattr(dec.func, "attr", None) == "method":
                    dbus_methods.append((node, dec))
        self.assertGreaterEqual(len(dbus_methods), 7)
        for fn, dec in dbus_methods:
            kw_names = {kw.arg: getattr(kw.value, "value", None) for kw in dec.keywords}
            self.assertEqual(kw_names.get("sender_keyword"), "sender", f"{fn.name} missing sender_keyword")
            first_stmt = fn.body[0]
            self.assertIsInstance(first_stmt, ast.Expr, f"{fn.name} must call _require_root first")
            self.assertIsInstance(first_stmt.value, ast.Call)
            self.assertEqual(getattr(first_stmt.value.func, "attr", None), "_require_root")


class TemplateSerializationTests(unittest.TestCase):
    def test_npz_roundtrip_and_large_octave_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "1000", "right-index-finger.npz")
            g1 = np.array([[1.5, 2.5, 3.0, 45.0, 0.8], [4.0, 5.0, 2.0, 90.0, 0.5]], dtype=np.float32)
            m1 = np.array([[0x00FF0100, -1], [0x01020304, 7]], dtype=np.int32)
            d1 = np.ones((2, 128), dtype=np.float32) * 3.5
            g2 = np.array([[9.0, 8.0, 1.0, 0.0, 0.2], [7.0, 6.0, 2.0, 180.0, 0.9]], dtype=np.float32)
            m2 = np.array([[12345678, 0], [87654321, 1]], dtype=np.int32)
            d2 = np.ones((2, 128), dtype=np.float32) * 7.25

            fm.save_templates_npz(path, [(g1, m1, d1), (g2, m2, d2)])
            loaded = fm.load_templates_npz(path)
            self.assertEqual(len(loaded), 2)
            np.testing.assert_array_equal(loaded[0][0], g1)
            np.testing.assert_array_equal(loaded[0][1], m1)
            np.testing.assert_array_equal(loaded[0][2], d1)
            np.testing.assert_array_equal(loaded[1][1], m2)

    def test_load_rejects_pickled_npz(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "evil.npz")
            np.savez(path, evil=np.array([{"a": 1}], dtype=object))
            with self.assertRaises(ValueError):
                fm.load_templates_npz(path)


class MatcherIsolationTests(unittest.TestCase):
    def setUp(self):
        self._orig_cv2 = fm.cv2
        fm.cv2 = _make_fake_cv2()
        self._tmp = tempfile.TemporaryDirectory()
        self.uids = {"bob": 1000, "bob_x": 1001}
        self.matcher = fm.FingerprintMatcher(
            enroll_dir=self._tmp.name, uid_resolver=lambda u: self.uids[u]
        )

    def tearDown(self):
        fm.cv2 = self._orig_cv2
        self._tmp.cleanup()

    @staticmethod
    def _frame(seed_byte):
        return bytes([seed_byte]) * (50 * 103)

    def test_uid_isolation_and_no_prefix_collision(self):
        self.assertTrue(self.matcher.enroll_finger("bob", "right-index-finger", [self._frame(10)]))
        self.assertTrue(self.matcher.enroll_finger("bob_x", "left-thumb", [self._frame(90)]))

        # Stored strictly under numeric UIDs
        self.assertTrue(os.path.isfile(os.path.join(self._tmp.name, "1000", "right-index-finger.npz")))
        self.assertTrue(os.path.isfile(os.path.join(self._tmp.name, "1001", "left-thumb.npz")))

        # Listing never leaks bob_x into bob
        self.assertEqual(self.matcher.get_enrolled_fingers("bob"), ["right-index-finger"])
        self.assertEqual(self.matcher.get_enrolled_fingers("bob_x"), ["left-thumb"])

        # Own frame matches; other user's frame does NOT
        finger, score = self.matcher.verify_finger(self._frame(10), "bob")
        self.assertEqual(finger, "right-index-finger")
        self.assertGreater(score, 15)

        finger_wrong, score_wrong = self.matcher.verify_finger(self._frame(90), "bob")
        self.assertIsNone(finger_wrong)
        self.assertEqual(score_wrong, 0)

        # Specific finger scoping
        self.assertEqual(self.matcher.verify_finger(self._frame(10), "bob", "left-thumb"), (None, 0))
        self.assertEqual(self.matcher.verify_finger(self._frame(10), "bob", "any")[0], "right-index-finger")

        # Deleting bob must NOT touch bob_x
        self.matcher.delete_user_fingers("bob")
        self.assertEqual(self.matcher.get_enrolled_fingers("bob"), [])
        self.assertEqual(self.matcher.get_enrolled_fingers("bob_x"), ["left-thumb"])

    def test_invalid_finger_names_rejected(self):
        for bad in ("../etc/passwd", "right-index-finger/../../x", "not-a-finger", ""):
            with self.assertRaises(ValueError):
                self.matcher.enroll_finger("bob", bad, [self._frame(10)])


class LegacyMigrationTests(unittest.TestCase):
    def setUp(self):
        self.mig = _load_script(
            os.path.join(PKG_ROOT, "bin", "egis-migrate-templates"),
            "egis_migrate_templates",
        )

    def test_parse_legacy_filename_with_underscores(self):
        self.assertEqual(
            self.mig.parse_legacy_filename("bob_x_right-index-finger.npy"),
            ("bob_x", "right-index-finger"),
        )
        self.assertIsNone(self.mig.parse_legacy_filename("bob_invalid-finger.npy"))

    def test_migrate_valid_legacy_and_block_pickle_exploit(self):
        executed = []

        class Exploit:
            def __reduce__(self):
                return (eval, ("1+1",))

        with tempfile.TemporaryDirectory() as tmp:
            # 1. Valid legacy .npy for a username containing an underscore (2 templates)
            packed_kp_1 = [((float(i), float(i + 1)), 3.0, 45.0, 0.5, 0x00FF0100, -1) for i in range(6)]
            des_1 = np.ones((6, 128), dtype=np.float32) * 2.0
            packed_kp_2 = [((float(i), float(i + 2)), 4.0, 90.0, 0.7, 0x00FF0200, 0) for i in range(8)]
            des_2 = np.ones((8, 128), dtype=np.float32) * 4.0
            legacy_arr = np.empty((2, 2), dtype=object)
            legacy_arr[0, 0], legacy_arr[0, 1] = packed_kp_1, des_1
            legacy_arr[1, 0], legacy_arr[1, 1] = packed_kp_2, des_2
            legacy_ok = os.path.join(tmp, "bob_x_left-thumb.npy")
            np.save(legacy_ok, legacy_arr)

            # 2. Malicious pickled .npy
            legacy_evil = os.path.join(tmp, "bob_right-index-finger.npy")
            np.save(legacy_evil, np.array([Exploit()], dtype=object))

            uids = {"bob": 1000, "bob_x": 1001}
            migrated, skipped, failed = self.mig.migrate_directory(
                tmp, uid_resolver=lambda u: uids[u], enforce_root=False
            )
            self.assertEqual((migrated, skipped, failed), (1, 0, 1))
            self.assertEqual(executed, [])
            self.assertFalse(os.path.exists(legacy_ok))
            self.assertFalse(os.path.exists(legacy_evil))
            self.assertTrue(os.path.exists(legacy_evil + ".legacy-failed"))

            dst = os.path.join(tmp, "1001", "left-thumb.npz")
            self.assertTrue(os.path.isfile(dst))
            loaded = fm.load_templates_npz(dst)
            self.assertEqual(len(loaded), 2)
            self.assertEqual(loaded[0][0].shape, (6, 5))
            self.assertEqual(int(loaded[0][1][0, 0]), 0x00FF0100)
            self.assertEqual(loaded[0][2].shape, (6, 128))
            self.assertEqual(loaded[1][0].shape, (8, 5))


if __name__ == "__main__":
    unittest.main()
