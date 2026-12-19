import unittest

from player_stats import parse_kda, parse_clock


class ParseTest(unittest.TestCase):
    def test_kda(self):
        self.assertEqual(parse_kda("2/1/3"), (2, 1, 3))
        self.assertEqual(parse_kda("12/0/15"), (12, 0, 15))
        for bad in (None, "", "2/1", "2/1/3/4", "a/1/3", "123/1/1"):
            self.assertIsNone(parse_kda(bad))

    def test_clock(self):
        self.assertEqual(parse_clock("09:02"), 542)
        self.assertEqual(parse_clock("0:05"), 5)
        for bad in (None, "", "9:2", "09:60", "0902"):
            self.assertIsNone(parse_clock(bad))

    def test_clock_colon_read_as_dot(self):
        # segment() keeps only a colon's lower dot, so the reader sees "09.02"
        self.assertEqual(parse_clock("09.02"), 542)


from player_stats import grid_rows


class GridTest(unittest.TestCase):
    def test_rows_are_interpolated(self):
        first = {"portrait": [100, 600, 40, 40], "gold": [150, 610, 60, 20]}
        rows = grid_rows(first, last_anchor=[100, 800, 40, 40], anchor="portrait")
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0], first)
        self.assertEqual(rows[2]["gold"], [150, 710, 60, 20])
        self.assertEqual(rows[4]["portrait"], [100, 800, 40, 40])

    def test_scaled_player_regions(self):  # Review Focus 1
        from ingame_stats_bot import scale_player_regions
        import numpy as np
        cfg = {"frame_size": [1000, 500], "player_regions": {"blue-1-gold": {"box": [100, 50, 20, 10], "channel": "min"}}}
        out = scale_player_regions(cfg, np.zeros((1000, 2000, 3), np.uint8))
        self.assertEqual(out["blue-1-gold"]["box"], (200, 100, 40, 20))


import json
import os

import numpy as np

from player_stats import icon_crop, is_empty_slot, CropTracker, gold_consistent, ICON_SIZE


def solid(bgr, size=40):
    return np.full((size, size, 3), bgr, np.uint8)


class CropTest(unittest.TestCase):
    def test_icon_crop_is_round(self):
        out = icon_crop(solid((0, 0, 255)))
        self.assertEqual(out.shape, (ICON_SIZE, ICON_SIZE, 4))
        self.assertEqual(out[0, 0, 3], 0)
        self.assertEqual(out[ICON_SIZE // 2, ICON_SIZE // 2, 3], 255)

    def test_empty_slot(self):
        self.assertTrue(is_empty_slot(solid((10, 10, 10))))
        self.assertFalse(is_empty_slot(solid((40, 120, 200))))

    def test_crop_accepted_after_three_same_reads(self):
        t = CropTracker()
        a = solid((40, 120, 200))
        self.assertEqual([t.feed(a) for _ in range(3)], [False, False, True])
        self.assertTrue(t.known and t.dirty and t.value.startswith("data:image/webp"))
        self.assertFalse(t.feed(a))

    def test_flicker_never_accepted(self):  # cooldown sweep
        t = CropTracker()
        a, b = solid((40, 120, 200)), solid((200, 40, 40))
        self.assertFalse(any(t.feed(x) for x in [a, b] * 4))

    def test_empty_slot_value_is_none(self):
        t = CropTracker()
        for _ in range(3):
            t.feed(solid((5, 5, 5)))
        self.assertTrue(t.known)
        self.assertIsNone(t.value)


class GoldTest(unittest.TestCase):
    def test_gold_consistent(self):
        self.assertTrue(gold_consistent([5130, 6161, 4344, 6476, 5351], 27_500))
        self.assertFalse(gold_consistent([5130, 6161, 4344, 6476, 9351], 27_500))
        self.assertTrue(gold_consistent([5130, None, 4344, 6476, 5351], 27_500))
        self.assertTrue(gold_consistent([5130, 6161, 4344, 6476, 5351], None))


SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ingame_samples")


from player_stats import match_faces, name_picture


class SampleFrameTest(unittest.TestCase):
    """Real frames in ingame_samples/ with their own boxes (config.json, not the operator's live
    calibration) and the values read off them by hand (truth.json)."""

    @unittest.skipUnless(os.path.exists(os.path.join(SAMPLES, "truth.json")), "no ingame_samples/truth.json yet (Task 0)")
    def test_sample_frames(self):
        import cv2
        from ingame_stats_bot import scale_player_regions, scaled_regions, crop, read_text, load_templates, parse_value
        with open(os.path.join(SAMPLES, "config.json")) as f:
            cfg = json.load(f)
        with open(os.path.join(SAMPLES, "truth.json")) as f:
            truth = json.load(f)
        templates = load_templates()
        for name, want in truth.items():
            frame = cv2.imread(os.path.join(SAMPLES, name))
            regions = {**scaled_regions(cfg, frame), **scale_player_regions(cfg, frame)}

            def read(key):
                r = regions[key]
                return read_text(crop(frame, r["box"]), r["channel"], templates)[0]

            if "clock" in want:
                with self.subTest(frame=name, box="clock"):
                    self.assertEqual(parse_clock(read("clock")), want["clock"])
            for side, stats in want.get("top", {}).items():
                for stat, value in stats.items():
                    with self.subTest(frame=name, box=f"{side}-{stat}"):
                        self.assertEqual(parse_value(read(f"{side}-{stat}"), stat), value)
            for side, want_pairing in want.get("pairing", {}).items():
                faces = [crop(frame, regions[f"{side}-{r}-face"]["box"]) for r in range(1, 6)]
                portraits = [crop(frame, regions[f"{side}-{r}-portrait"]["box"]) for r in range(1, 6)]
                with self.subTest(frame=name, pairing=side):
                    self.assertEqual(match_faces(faces, portraits), tuple(want_pairing))
                for r in range(1, 6):
                    with self.subTest(frame=name, box=f"{side}-{r}-name"):
                        self.assertIsNotNone(name_picture(crop(frame, regions[f"{side}-{r}-name"]["box"])))
            for row, vals in want.items():
                if not isinstance(vals, dict) or "empty_items" not in vals:
                    continue
                with self.subTest(frame=name, box=f"{row}-gold"):
                    self.assertEqual(parse_value(read(f"{row}-gold"), "gold"), vals["gold"])
                with self.subTest(frame=name, box=f"{row}-kda"):
                    # a KDA half covered (e.g. by an item icon) must read as nothing, never as wrong numbers
                    want_kda = None if vals.get("kda_hidden") else (vals["k"], vals["d"], vals["a"])
                    self.assertEqual(parse_kda(read(f"{row}-kda")), want_kda)
                for slot in range(1, 7):
                    with self.subTest(frame=name, row=row, slot=slot):
                        box = regions[f"{row}-item-{slot}"]["box"]
                        self.assertEqual(is_empty_slot(crop(frame, box)), slot in vals["empty_items"])


from player_stats import players_message


class MessageTest(unittest.TestCase):
    def test_partial_then_full(self):
        t = CropTracker()
        for _ in range(3):
            t.feed(solid((40, 120, 200)))
        crops = {"blue-1-item-1": t, "blue-1-item-2": CropTracker()}
        values = {"blue-1": {"gold": 5130, "k": 2, "d": 1, "a": 3}}
        msg = players_message(542, values, crops, full=False)
        self.assertEqual(msg["type"], "ingame-players")
        self.assertEqual(msg["players"], [{"side": "blue", "row": 1, "gold": 5130, "k": 2, "d": 1, "a": 3}])
        self.assertEqual(list(msg["crops"]), ["blue-1-item-1"])
        self.assertEqual(players_message(542, values, crops, full=False)["crops"], {})
        self.assertEqual(list(players_message(542, values, crops, full=True)["crops"]), ["blue-1-item-1"])


from types import SimpleNamespace

from player_stats import player_values


class PlayerValuesTest(unittest.TestCase):
    def test_only_confirmed_values_by_row(self):
        tr = {"clock": SimpleNamespace(value=542), "blue-1-gold": SimpleNamespace(value=5130),
              "blue-1-k": SimpleNamespace(value=2), "blue-1-d": SimpleNamespace(value=None),
              "red-5-a": SimpleNamespace(value=0)}
        self.assertEqual(player_values(tr), {"blue-1": {"gold": 5130, "k": 2}, "red-5": {"a": 0}})


from player_stats import match_faces, PairTracker, apply_pairing, pair_crops, name_picture, PAIR_AGREE, NAME_SCALE


def icon(seed):
    """A distinct 60x60 'hero icon': smooth random colour blobs."""
    rng = np.random.default_rng(seed)
    img = rng.integers(0, 256, (6, 6, 3)).astype(np.uint8)
    return cv2.resize(img, (60, 60), interpolation=cv2.INTER_CUBIC)


def as_face(img):
    """The side-list version: zoomed in more, with a dark dot and a level number on top."""
    face = cv2.resize(img[6:54, 6:54], (40, 40), interpolation=cv2.INTER_AREA)
    cv2.circle(face, (5, 5), 4, (0, 0, 0), -1)
    cv2.putText(face, "6", (1, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
    return face


import cv2


class PairingTest(unittest.TestCase):
    def test_match_faces_finds_the_shuffle(self):
        icons = [icon(s) for s in range(5)]
        order = (3, 1, 5, 2, 4)  # list row L is panel row order[L-1]
        portraits = [None] * 5
        for list_row, panel_row in enumerate(order):
            portraits[panel_row - 1] = cv2.resize(icons[list_row], (34, 34), interpolation=cv2.INTER_AREA)
        faces = [as_face(i) for i in icons]
        self.assertEqual(match_faces(faces, portraits), order)

    def test_match_faces_refuses_a_tie(self):
        icons = [icon(s) for s in (0, 0, 2, 3, 4)]  # two players look the same
        portraits = [cv2.resize(i, (34, 34)) for i in icons]
        self.assertIsNone(match_faces([as_face(i) for i in icons], portraits))

    def test_pair_tracker_needs_agreement_and_keeps_the_last(self):
        t = PairTracker()
        for _ in range(PAIR_AGREE - 1):
            self.assertFalse(t.feed((1, 2, 3, 4, 5)))
        self.assertIsNone(t.value)
        self.assertTrue(t.feed((1, 2, 3, 4, 5)))
        self.assertEqual(t.value, (1, 2, 3, 4, 5))
        self.assertFalse(t.feed(None))  # a failed check (e.g. a dead, greyed portrait) keeps it
        self.assertEqual(t.value, (1, 2, 3, 4, 5))
        for _ in range(PAIR_AGREE - 1):
            t.feed((2, 1, 3, 4, 5))
        self.assertEqual(t.value, (1, 2, 3, 4, 5))
        self.assertTrue(t.feed((2, 1, 3, 4, 5)))
        self.assertEqual(t.value, (2, 1, 3, 4, 5))

    def test_apply_pairing_moves_kda_to_the_panel_row(self):
        values = {"blue-1": {"gold": 100, "k": 1, "d": 0, "a": 2}, "blue-2": {"gold": 200, "k": 5, "d": 5, "a": 5},
                  "red-1": {"gold": 300, "k": 7, "d": 7, "a": 7}}
        out = apply_pairing(values, {"blue": (2, 1, 3, 4, 5), "red": None})
        self.assertEqual(out["blue-1"], {"gold": 100, "k": 5, "d": 5, "a": 5})
        self.assertEqual(out["blue-2"], {"gold": 200, "k": 1, "d": 0, "a": 2})
        self.assertEqual(out["red-1"], {"gold": 300})  # unpaired side: no KDA rather than the wrong one

    def test_apply_pairing_moves_the_name_too(self):
        values = {"blue-1": {"gold": 100, "name": "Tsue"}, "blue-2": {"gold": 200, "name": "Dutch"}}
        out = apply_pairing(values, {"blue": (2, 1, 3, 4, 5)})
        self.assertEqual(out, {"blue-1": {"gold": 100, "name": "Dutch"}, "blue-2": {"gold": 200, "name": "Tsue"}})

    def test_pair_crops_renames_names_and_hides_faces(self):
        crops = {"blue-1-portrait": "p1", "blue-1-item-1": "i1", "blue-1-name": "n1", "blue-2-name": "n2",
                 "blue-1-face": "f1", "red-1-name": "rn1"}
        out = pair_crops(crops, {"blue": (2, 1, 3, 4, 5), "red": None})
        self.assertEqual(out, {"blue-1-portrait": "p1", "blue-1-item-1": "i1", "blue-2-name": "n1", "blue-1-name": "n2"})


class NamePictureTest(unittest.TestCase):
    def test_letters_only_on_transparent(self):
        img = np.full((22, 120, 3), (150, 90, 30), np.uint8)  # the blue list background
        cv2.putText(img, "Ab12", (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        img[0:5, 90:110] = 255     # map detail running into the top edge
        img[19:21, 40:42] = 255    # a speck below the letters
        out = name_picture(img)
        self.assertEqual(out.shape[2], 4)
        a = out[:, :, 3]
        self.assertGreater(int((a > 128).sum()), 40)          # the letters are there
        self.assertLess(out.shape[1], NAME_SCALE * 50)        # trimmed to them (x 7-40): the blob at x 90 is gone
        self.assertTrue((out[:, :, :3][a > 128] > 200).all())  # white letters
        self.assertEqual(out.shape[0], 22 * NAME_SCALE)       # full box height: every name at one scale
        self.assertEqual(int(out[19 * NAME_SCALE:, :, 3].max()), 0)  # the speck below the letters is gone

    def test_short_and_tall_names_share_a_scale(self):
        def pic(text):
            img = np.full((22, 120, 3), (150, 90, 30), np.uint8)
            cv2.putText(img, text, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
            return name_picture(img)
        self.assertEqual(pic("ceau").shape[0], pic("Tsue").shape[0])  # no ascenders must not mean bigger letters

    def test_nothing_to_show(self):
        self.assertIsNone(name_picture(np.full((22, 120, 3), (150, 90, 30), np.uint8)))


from player_stats import NameTracker, NAME_AGREE, NAME_MIN_SCORE, _ctc_decode, ocr_input


class NameTextTest(unittest.TestCase):
    def test_ctc_decode_averages_only_decoded_characters(self):
        chars = ["blank", "a", "b"]
        preds = np.zeros((1, 5, 3), np.float32)
        preds[0, 0, 0] = 0.99  # blank
        preds[0, 1, 1] = 0.90  # 'a'
        preds[0, 2, 1] = 0.80  # duplicate 'a' (skipped)
        preds[0, 3, 2] = 0.80  # 'b'
        preds[0, 4, 0] = 0.99  # blank
        text, score = _ctc_decode(preds, chars)
        self.assertEqual(text, "ab")
        self.assertAlmostEqual(score, 0.85, places=6)

        blank_only = np.zeros((1, 3, 3), np.float32)
        blank_only[:, :, 0] = 1.0
        self.assertEqual(_ctc_decode(blank_only, chars), ("", 0.0))

    def test_name_needs_agreeing_confident_reads(self):
        t = NameTracker()
        for _ in range(NAME_AGREE - 1):
            self.assertFalse(t.feed("Tsue", 0.8))
        self.assertFalse(t.feed("Tsue", NAME_MIN_SCORE - 0.1))  # an unsure read breaks the streak
        for _ in range(NAME_AGREE - 1):
            self.assertFalse(t.feed("Tsue", 0.8))
        self.assertTrue(t.feed("Tsue", 0.8))
        self.assertEqual(t.value, "Tsue")
        self.assertFalse(t.feed("Tsue", 0.9))

    def test_blank_reads_never_count(self):
        t = NameTracker()
        for _ in range(NAME_AGREE + 1):
            t.feed("  ", 0.99)
            t.feed(None, 0.0)
        self.assertIsNone(t.value)

    def test_ocr_input_is_white_letters_on_black(self):
        pic = np.zeros((30, 50, 4), np.uint8)
        pic[:, :, :3] = 255
        pic[10:20, 10:40, 3] = 255
        img = ocr_input(pic)
        self.assertEqual(img.shape[2], 3)
        self.assertEqual(img.shape[:2], (30 + 16, 50 + 16))  # a border for the recogniser
        self.assertEqual(int(img[0, 0].max()), 0)
        self.assertEqual(int(img[8 + 15, 8 + 25].min()), 255)


class SampleNamesTest(unittest.TestCase):
    """Names read as text on the real frame: all 10 names match truth."""

    @unittest.skipUnless(os.path.exists(os.path.join(SAMPLES, "truth.json")), "no ingame_samples/truth.json yet (Task 0)")
    def test_sample_names(self):
        try:
            import rapidocr_onnxruntime  # noqa: F401
        except ImportError:
            self.skipTest("rapidocr-onnxruntime not installed")
        from ingame_stats_bot import scale_player_regions, crop
        from player_stats import NameOCR
        with open(os.path.join(SAMPLES, "config.json")) as f:
            cfg = json.load(f)
        with open(os.path.join(SAMPLES, "truth.json")) as f:
            truth = json.load(f)
        ocr = NameOCR()
        for frame_name, want in truth.items():
            if "names" not in want:
                continue
            frame = cv2.imread(os.path.join(SAMPLES, frame_name))
            regions = scale_player_regions(cfg, frame)
            read = 0
            for side, names in want["names"].items():
                for r, true_name in enumerate(names, 1):
                    t = NameTracker()
                    pic = name_picture(crop(frame, regions[f"{side}-{r}-name"]["box"]))
                    for _ in range(NAME_AGREE):
                        t.feed(*ocr.read(pic))
                    if t.value is not None:
                        read += 1
                        self.assertEqual(t.value, true_name)
            self.assertEqual(read, 10)


class ReaderGoldTest(unittest.TestCase):
    def test_gold_past_ten_thousand(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import ingame_stats_bot as bot
        cfg = {"frame_size": [20, 20], "player_regions": {"blue-1-gold": {"box": [0, 0, 9, 9], "channel": "min"}}}
        reader = bot.PlayerReader(cfg, SimpleNamespace(image=None, fps=4))
        frame = np.zeros((20, 20, 3), np.uint8)
        for text, want in (("9942", 9942), ("10.0k", 10000), ("10.6k", 10600)):
            with patch.object(bot, "read_text", return_value=(text, 0.9)):
                for _ in range(bot.AGREE_READS):
                    reader.read_clock(frame, {}, {})
                    reader.read(frame, {}, {}, {})
            self.assertEqual(reader.values()["blue-1"]["gold"], want)


class ReaderNamesTest(unittest.TestCase):
    """The bot's PlayerReader on the real frame: names confirmed after NAME_AGREE reads and sent,
    with the pairing applied, on the panel row of the right player."""

    @unittest.skipUnless(os.path.exists(os.path.join(SAMPLES, "truth.json")), "no ingame_samples/truth.json yet (Task 0)")
    def test_reader_sends_names_on_the_paired_rows(self):
        try:
            import rapidocr_onnxruntime  # noqa: F401
        except ImportError:
            self.skipTest("rapidocr-onnxruntime not installed")
        from types import SimpleNamespace
        from ingame_stats_bot import PlayerReader, load_templates
        with open(os.path.join(SAMPLES, "config.json")) as f:
            cfg = json.load(f)
        frame = cv2.imread(os.path.join(SAMPLES, "02_midgame.png"))
        reader = PlayerReader(cfg, SimpleNamespace(image="02_midgame.png", fps=4))
        templates = load_templates()
        for _ in range(max(NAME_AGREE, PAIR_AGREE)):
            reader.read_clock(frame, templates, {})
            reader.read(frame, templates, {}, {})
        names = {k: v.get("name") for k, v in reader.values().items()}
        # panel rows (bottom panel order)
        self.assertEqual(names, {"blue-1": "Tsue", "blue-2": "Andru1", "blue-3": "Dutch van der Linde", "blue-4": "vi1l",
                                 "blue-5": "AO Aerol", "red-1": "UNCLE SHI", "red-2": "medisina", "red-3": "Icke.",
                                 "red-4": "ceau", "red-5": "UNCLE EOS"})
