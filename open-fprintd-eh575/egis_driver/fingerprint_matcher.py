import os
import stat
import tempfile
import time
import numpy as np

try:
    import pwd
except ImportError:  # Non-POSIX (e.g., unit tests on Windows)
    pwd = None

try:
    import cv2
except ImportError:  # Allow importing serialization/constants without OpenCV
    cv2 = None

TEMPLATE_FORMAT_VERSION = 1

VALID_FINGERS = frozenset({
    "left-thumb",
    "left-index-finger",
    "left-middle-finger",
    "left-ring-finger",
    "left-little-finger",
    "right-thumb",
    "right-index-finger",
    "right-middle-finger",
    "right-ring-finger",
    "right-little-finger",
})


def _default_uid_resolver(username):
    if pwd is None:
        raise RuntimeError("POSIX pwd module is unavailable; pass a custom uid_resolver")
    return pwd.getpwnam(username).pw_uid


def _chmod_best_effort(path, mode):
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def arrays_from_keypoints(kp):
    """Convert OpenCV KeyPoint objects into plain numeric NumPy arrays."""
    count = len(kp)
    kp_geom = np.empty((count, 5), dtype=np.float32)
    kp_meta = np.empty((count, 2), dtype=np.int32)
    for i, p in enumerate(kp):
        kp_geom[i, 0] = p.pt[0]
        kp_geom[i, 1] = p.pt[1]
        kp_geom[i, 2] = p.size
        kp_geom[i, 3] = p.angle
        kp_geom[i, 4] = p.response
        kp_meta[i, 0] = p.octave
        kp_meta[i, 1] = p.class_id
    return kp_geom, kp_meta


def arrays_from_packed_keypoints(packed_kp):
    """Convert legacy (pt, size, angle, response, octave, class_id) tuples to arrays."""
    count = len(packed_kp)
    kp_geom = np.empty((count, 5), dtype=np.float32)
    kp_meta = np.empty((count, 2), dtype=np.int32)
    for i, (pt, sz, ang, resp, octv, cid) in enumerate(packed_kp):
        kp_geom[i, 0] = float(pt[0])
        kp_geom[i, 1] = float(pt[1])
        kp_geom[i, 2] = float(sz)
        kp_geom[i, 3] = float(ang)
        kp_geom[i, 4] = float(resp)
        kp_meta[i, 0] = int(octv)
        kp_meta[i, 1] = int(cid)
    return kp_geom, kp_meta


def keypoints_from_arrays(kp_geom, kp_meta):
    """Reconstruct OpenCV KeyPoint objects from plain numeric NumPy arrays."""
    if cv2 is None:
        raise RuntimeError("OpenCV (cv2) is required to build KeyPoint objects")
    return [
        cv2.KeyPoint(
            x=float(g[0]),
            y=float(g[1]),
            size=float(g[2]),
            angle=float(g[3]),
            response=float(g[4]),
            octave=int(m[0]),
            class_id=int(m[1]),
        )
        for g, m in zip(kp_geom, kp_meta)
    ]


def save_templates_npz(file_path, templates):
    """Atomically save templates as a pickle-free v1 .npz file (mode 0600).

    templates: sequence of (kp_geom[K,5] float32, kp_meta[K,2] int32, des[K,128] float32).
    """
    if not templates:
        raise ValueError("Cannot save an empty template list")

    offsets = [0]
    geom_chunks = []
    meta_chunks = []
    des_chunks = []

    for kp_geom, kp_meta, des in templates:
        g = np.asarray(kp_geom, dtype=np.float32)
        m = np.asarray(kp_meta, dtype=np.int32)
        d = np.asarray(des, dtype=np.float32)
        if g.ndim != 2 or g.shape[1] != 5:
            raise ValueError(f"Invalid kp_geom shape: {g.shape}")
        if m.ndim != 2 or m.shape[1] != 2 or m.shape[0] != g.shape[0]:
            raise ValueError(f"Invalid kp_meta shape: {m.shape}")
        if d.ndim != 2 or d.shape[1] != 128 or d.shape[0] != g.shape[0]:
            raise ValueError(f"Invalid descriptors shape: {d.shape}")
        geom_chunks.append(g)
        meta_chunks.append(m)
        des_chunks.append(d)
        offsets.append(offsets[-1] + g.shape[0])

    parent = os.path.dirname(file_path)
    os.makedirs(parent, mode=0o700, exist_ok=True)
    _chmod_best_effort(parent, 0o700)

    fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", suffix=".npz", dir=parent)
    try:
        _chmod_best_effort(tmp_path, 0o600)
        with os.fdopen(fd, "wb") as f:
            np.savez(
                f,
                format_version=np.array(TEMPLATE_FORMAT_VERSION, dtype=np.int32),
                offsets=np.asarray(offsets, dtype=np.int32),
                kp_geom=np.vstack(geom_chunks),
                kp_meta=np.vstack(meta_chunks),
                descriptors=np.vstack(des_chunks),
            )
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, file_path)
        _chmod_best_effort(file_path, 0o600)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def load_templates_npz(file_path):
    """Load templates from a v1 .npz file with allow_pickle=False."""
    if os.path.islink(file_path):
        raise ValueError(f"Refusing to follow symlink: {file_path}")

    with np.load(file_path, allow_pickle=False) as data:
        required = {"format_version", "offsets", "kp_geom", "kp_meta", "descriptors"}
        if not required.issubset(data.files):
            raise ValueError(f"Missing keys in {file_path}")

        version = data["format_version"]
        if version.ndim != 0 or int(version.item()) != TEMPLATE_FORMAT_VERSION:
            raise ValueError(f"Unsupported template format version: {version}")

        offsets = data["offsets"]
        kp_geom = data["kp_geom"]
        kp_meta = data["kp_meta"]
        descriptors = data["descriptors"]

        if offsets.dtype != np.int32 or offsets.ndim != 1 or len(offsets) < 2:
            raise ValueError("Invalid offsets array")
        if kp_geom.dtype != np.float32 or kp_geom.ndim != 2 or kp_geom.shape[1] != 5:
            raise ValueError("Invalid kp_geom array")
        if kp_meta.dtype != np.int32 or kp_meta.ndim != 2 or kp_meta.shape != (kp_geom.shape[0], 2):
            raise ValueError("Invalid kp_meta array")
        if descriptors.dtype != np.float32 or descriptors.ndim != 2 or descriptors.shape != (kp_geom.shape[0], 128):
            raise ValueError("Invalid descriptors array")

        total = kp_geom.shape[0]
        if int(offsets[0]) != 0 or int(offsets[-1]) != total:
            raise ValueError("Offset bounds do not match keypoint count")

        templates = []
        for i in range(len(offsets) - 1):
            start = int(offsets[i])
            end = int(offsets[i + 1])
            if end < start or end > total:
                raise ValueError("Non-monotonic offsets")
            if end - start >= 2:
                templates.append((
                    kp_geom[start:end].copy(),
                    kp_meta[start:end].copy(),
                    descriptors[start:end].copy(),
                ))
        return templates


class FingerprintMatcher:
    def __init__(self, enroll_dir="/var/lib/open-fprintd/egis", uid_resolver=None):
        if cv2 is None:
            raise RuntimeError("OpenCV (cv2) is required to run FingerprintMatcher")

        self.enroll_dir = enroll_dir
        self._uid_resolver = uid_resolver or _default_uid_resolver

        if not os.path.exists(enroll_dir):
            try:
                os.makedirs(enroll_dir, mode=0o700, exist_ok=True)
            except PermissionError:
                print(f"[MATCHER] ERROR: Cannot create {enroll_dir}. Run as root.")
        _chmod_best_effort(enroll_dir, 0o700)

        # SIFT Configuration
        self.sift = cv2.SIFT_create()

        # FLANN Configuration (KD-Tree for SIFT)
        self._index_params = dict(algorithm=1, trees=5)
        self._search_params = dict(checks=50)

        # Per-UID isolated indices: uid -> {flann, descriptor_map, cached_templates, train_descriptors}
        self.user_indices = {}

        self.rebuild_index()

    def _resolve_uid(self, username):
        if not isinstance(username, str) or not username:
            return None
        try:
            uid = int(self._uid_resolver(username))
        except (KeyError, ValueError, TypeError):
            return None
        if uid < 0:
            return None
        return uid

    @staticmethod
    def _validate_finger(finger_name):
        if finger_name not in VALID_FINGERS:
            raise ValueError(f"Invalid finger name: {finger_name!r}")
        return finger_name

    def _user_dir(self, uid):
        return os.path.join(self.enroll_dir, str(uid))

    def _preprocess(self, img_array):
        """Standard preprocessing pipeline for SIFT."""
        img = cv2.normalize(img_array, None, 0, 255, cv2.NORM_MINMAX).astype("uint8")
        img = cv2.equalizeHist(img)
        img = cv2.GaussianBlur(img, (3, 3), 0)
        return img

    def rebuild_user_index(self, uid):
        """Build an isolated FLANN KD-Tree for a single numeric UID."""
        user_dir = self._user_dir(uid)
        if not os.path.isdir(user_dir) or os.path.islink(user_dir):
            self.user_indices.pop(uid, None)
            return

        all_descriptors = []
        descriptor_map = []
        cached_templates = {}
        current_idx_offset = 0

        for filename in sorted(os.listdir(user_dir)):
            if not filename.endswith(".npz"):
                continue
            finger = filename[:-4]
            if finger not in VALID_FINGERS:
                continue

            full_path = os.path.join(user_dir, filename)
            try:
                raw_templates = load_templates_npz(full_path)
                unpacked_templates = []
                for t_idx, (kp_geom, kp_meta, des) in enumerate(raw_templates):
                    if des is None or len(des) < 2:
                        continue
                    kp = keypoints_from_arrays(kp_geom, kp_meta)
                    unpacked_templates.append((kp, des))
                    all_descriptors.append(des)
                    num_des = len(des)
                    descriptor_map.append({
                        "start": current_idx_offset,
                        "end": current_idx_offset + num_des,
                        "finger": finger,
                        "idx": t_idx,
                    })
                    current_idx_offset += num_des

                if unpacked_templates:
                    cached_templates[finger] = unpacked_templates
            except Exception as e:
                print(f"[MATCHER] Failed to load uid={uid} {filename}: {e}")

        if all_descriptors:
            train_descriptors = np.vstack(all_descriptors)
            flann = cv2.FlannBasedMatcher(self._index_params, self._search_params)
            flann.add([train_descriptors])
            flann.train()
            self.user_indices[uid] = {
                "flann": flann,
                "descriptor_map": descriptor_map,
                "cached_templates": cached_templates,
                "train_descriptors": train_descriptors,
            }
        else:
            self.user_indices.pop(uid, None)

    def rebuild_index(self):
        """Load all UID-scoped .npz templates and build per-UID FLANN indices."""
        print("[MATCHER] Rebuilding per-UID FLANN indices...")
        start_t = time.time()
        self.user_indices = {}

        if not os.path.isdir(self.enroll_dir):
            return

        total_features = 0
        for entry in sorted(os.listdir(self.enroll_dir)):
            if not entry.isdigit():
                continue
            uid = int(entry)
            self.rebuild_user_index(uid)
            if uid in self.user_indices:
                total_features += len(self.user_indices[uid]["train_descriptors"])

        print(
            f"[MATCHER] Built indices for {len(self.user_indices)} user(s) "
            f"in {time.time() - start_t:.2f}s. Total features: {total_features}"
        )

    def enroll_finger(self, username, finger_name, raw_frames):
        """Enroll (replace) a finger for a user under <enroll_dir>/<uid>/<finger>.npz."""
        uid = self._resolve_uid(username)
        if uid is None:
            print(f"[MATCHER] Unknown user: {username!r}")
            return False

        self._validate_finger(finger_name)

        new_templates = []
        print(f"[MATCHER] Enrolling uid={uid} finger={finger_name} ({len(raw_frames)} scans)...")

        for raw in raw_frames:
            img_arr = np.frombuffer(bytes(raw), dtype=np.uint8).reshape((50, 103))
            img = self._preprocess(img_arr)
            kp, des = self.sift.detectAndCompute(img, None)

            if des is not None and len(kp) > 5:
                kp_geom, kp_meta = arrays_from_keypoints(kp)
                new_templates.append((kp_geom, kp_meta, des.astype(np.float32, copy=False)))

        if not new_templates:
            return False

        file_path = os.path.join(self._user_dir(uid), f"{finger_name}.npz")
        save_templates_npz(file_path, new_templates)
        print(f"[MATCHER] Saved {len(new_templates)} template(s) for uid={uid} finger={finger_name}")

        self.rebuild_user_index(uid)
        return True

    def verify_finger(self, raw_frame, username, finger_name=None):
        """Verify raw_frame strictly against templates belonging to username's UID.

        If finger_name is None, "", or "any", all enrolled fingers for that UID
        are considered; otherwise only the named finger is checked.
        Returns (matched_finger, inliers) or (None, 0).
        """
        uid = self._resolve_uid(username)
        if uid is None or uid not in self.user_indices:
            return None, 0

        specific_finger = None
        if finger_name and finger_name != "any":
            if finger_name not in VALID_FINGERS:
                return None, 0
            specific_finger = finger_name

        user_idx = self.user_indices[uid]
        if specific_finger and specific_finger not in user_idx["cached_templates"]:
            return None, 0

        img_arr = np.frombuffer(bytes(raw_frame), dtype=np.uint8).reshape((50, 103))
        img = self._preprocess(img_arr)
        kp_live, des_live = self.sift.detectAndCompute(img, None)

        if des_live is None or len(kp_live) < 4:
            return None, 0

        if len(user_idx["train_descriptors"]) < 2:
            return None, 0

        matches = user_idx["flann"].knnMatch(des_live, k=2)

        good_matches = []
        for pair in matches:
            if len(pair) < 2:
                continue
            m, n = pair
            if m.distance < 0.85 * n.distance:
                good_matches.append(m)

        if len(good_matches) < 4:
            return None, 0

        candidate_votes = {}
        for m in good_matches:
            global_idx = m.trainIdx
            found_owner = None
            for entry in user_idx["descriptor_map"]:
                if entry["start"] <= global_idx < entry["end"]:
                    found_owner = entry
                    break

            if found_owner:
                if specific_finger and found_owner["finger"] != specific_finger:
                    continue
                key = (found_owner["finger"], found_owner["idx"])
                candidate_votes.setdefault(key, [])
                local_train_idx = global_idx - found_owner["start"]
                new_m = cv2.DMatch(m.queryIdx, local_train_idx, m.imgIdx, m.distance)
                candidate_votes[key].append(new_m)

        if not candidate_votes:
            return None, 0

        sorted_candidates = sorted(
            candidate_votes.items(), key=lambda item: len(item[1]), reverse=True
        )
        best_candidate_key, best_candidate_matches = sorted_candidates[0]
        finger, t_idx = best_candidate_key

        if finger not in user_idx["cached_templates"]:
            return None, 0
        kp_stored, _ = user_idx["cached_templates"][finger][t_idx]

        if len(best_candidate_matches) < 4:
            return None, 0

        src_pts = np.float32(
            [kp_live[m.queryIdx].pt for m in best_candidate_matches]
        ).reshape(-1, 1, 2)
        dst_pts = np.float32(
            [kp_stored[m.trainIdx].pt for m in best_candidate_matches]
        ).reshape(-1, 1, 2)

        _, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 10.0)
        if mask is not None:
            inliers = int(np.sum(mask))
            if inliers > 15:
                return finger, inliers

        return None, 0

    def get_enrolled_fingers(self, username):
        """Return sorted list of enrolled fingers strictly for username's UID."""
        uid = self._resolve_uid(username)
        if uid is None:
            return []

        user_dir = self._user_dir(uid)
        if not os.path.isdir(user_dir) or os.path.islink(user_dir):
            return []

        fingers = []
        for filename in sorted(os.listdir(user_dir)):
            if filename.endswith(".npz"):
                finger = filename[:-4]
                if finger in VALID_FINGERS:
                    fingers.append(finger)
        return fingers

    def delete_user_fingers(self, username):
        """Remove all enrolled fingers strictly for username's UID."""
        uid = self._resolve_uid(username)
        if uid is None:
            return

        user_dir = self._user_dir(uid)
        if not os.path.isdir(user_dir) or os.path.islink(user_dir):
            return

        deleted = False
        for filename in os.listdir(user_dir):
            if filename.endswith(".npz"):
                full_path = os.path.join(user_dir, filename)
                if not os.path.islink(full_path):
                    os.remove(full_path)
                    deleted = True

        try:
            if not os.listdir(user_dir):
                os.rmdir(user_dir)
        except OSError:
            pass

        if deleted:
            self.rebuild_user_index(uid)
