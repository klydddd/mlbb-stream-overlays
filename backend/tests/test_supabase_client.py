import json
import os
import tempfile
import unittest

from supabase_client import Uploader


def write(dir, name, row):
    path = os.path.join(dir, name)
    with open(path, "w") as f:
        json.dump({**row, "uploaded": False}, f)
    return path


def load(path):
    with open(path) as f:
        return json.load(f)


class UploaderTest(unittest.TestCase):
    def test_success_marks_file_uploaded(self):
        d = tempfile.mkdtemp(); sent = []
        p = write(d, "a.json", {"id": "a", "status": "live"})
        Uploader(d, send=sent.append, background=False).push({"id": "a", "status": "live"}, p)
        self.assertEqual(sent[0]["id"], "a")
        self.assertNotIn("uploaded", sent[0])
        self.assertTrue(load(p)["uploaded"])

    def test_failed_upload_is_retried_on_next_success(self):  # Review Focus 4
        d = tempfile.mkdtemp(); sent = []; online = [False]
        def send(row):
            if not online[0]: raise RuntimeError("offline")
            sent.append(row["id"])
        up = Uploader(d, send=send, background=False)
        pa = write(d, "a.json", {"id": "a", "status": "final"})
        up.push({"id": "a", "status": "final"}, pa)
        self.assertFalse(load(pa)["uploaded"])
        online[0] = True
        pb = write(d, "b.json", {"id": "b", "status": "live"})
        up.push({"id": "b", "status": "live"}, pb)
        self.assertEqual(sorted(sent), ["a", "b"])
        self.assertTrue(load(pa)["uploaded"])

    def test_background_sends_newest_row_per_game(self):
        import threading
        d = tempfile.mkdtemp(); sent = []; gate = threading.Event()
        def send(row):
            gate.wait(5)
            sent.append((row["id"], row["n"]))
        up = Uploader(d, send=send)
        for n in range(3):  # the first may already be in flight; later ones collapse to the newest
            up.push({"id": "a", "status": "live", "n": n}, write(d, "a.json", {"id": "a", "status": "live", "n": n}))
        gate.set()
        up.close()
        self.assertEqual(sent[-1], ("a", 2))
        self.assertLessEqual(len(sent), 2)
        self.assertTrue(load(os.path.join(d, "a.json"))["uploaded"])


class OnSentTest(unittest.TestCase):
    def test_on_sent_only_for_sent_final_rows(self):
        d = tempfile.mkdtemp(); seen = []; online = [True]
        def send(row):
            if not online[0]: raise RuntimeError("offline")
        up = Uploader(d, send=send, background=False, on_sent=lambda row: seen.append(row["id"]))
        up.push({"id": "live", "status": "live"}, write(d, "l.json", {"id": "live", "status": "live"}))
        up.push({"id": "fin", "status": "final"}, write(d, "f.json", {"id": "fin", "status": "final"}))
        online[0] = False
        up.push({"id": "off", "status": "final"}, write(d, "o.json", {"id": "off", "status": "final"}))
        self.assertEqual(seen, ["fin"])
