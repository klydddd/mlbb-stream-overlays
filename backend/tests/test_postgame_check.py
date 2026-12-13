import json
import os
import unittest

import postgame_check as pc

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "postgame_samples")


def config():
    with open(os.path.join(SAMPLES, "config.json")) as f:
        return json.load(f)


def sample_bytes(name):
    with open(os.path.join(SAMPLES, name), "rb") as f:
        return f.read()


class SamplesTest(unittest.TestCase):
    def test_samples_list_known_names(self):
        names = pc.samples()
        self.assertIn("1.png", names)
        self.assertEqual(set(names), set(config()) & set(names))
        self.assertEqual(names.index("1.png"), 0)

    def test_sample_path_refuses_unknown(self):
        for name in ("../server/server.py", "nope.png", "", "config.json"):
            self.assertIsNone(pc.sample_path(name), name)
        self.assertTrue(os.path.isfile(pc.sample_path("6.png")))


class BoxesTest(unittest.TestCase):
    def test_drawn_boxes_round_trip(self):
        regions = config()["6.png"]
        self.assertEqual(pc.expand(pc.drawn_boxes(regions)), regions)

    def test_text_boxes_round_trip(self):
        regions = config()["1.png"]
        drawn = pc.drawn_boxes(regions)
        self.assertIn("duration", drawn)
        self.assertIn("kda", drawn["left"])
        self.assertEqual(pc.expand(drawn), regions)

    def test_expand_rejects_bad_box(self):
        good = pc.drawn_boxes(config()["6.png"])
        for broken in ({"portrait": [1, 2, 0, 40]}, {"item-3": None}, {"last": [1, 2, 3]}, {"item-1": [1, 2, "a", 4]}):
            drawn = json.loads(json.dumps(good))
            for part, box in broken.items():
                if box is None:
                    del drawn["left"][part]
                else:
                    drawn["left"][part] = box
            with self.assertRaises(ValueError, msg=str(broken)):
                pc.expand(drawn)
        with self.assertRaises(ValueError):
            pc.expand({"left": good["left"]})


class ReadTest(unittest.TestCase):
    def test_store_rejects_non_image(self):
        with self.assertRaises(ValueError):
            pc.store(b"hello")

    def test_read_sample_6(self):
        image_id, w, h = pc.store(sample_bytes("6.png"))
        self.assertEqual((w, h), (2532, 1170))
        out = pc.read(image_id, pc.drawn_boxes(config()["6.png"]))
        self.assertEqual(len(out["regions"]), 70)
        self.assertEqual(out["read"]["right-1"]["items"][4], "valkyrie-s-shield")
        self.assertEqual(out["read"]["left-4"]["hero"], "lunox")
        self.assertEqual(out["score"], {"answered": 70, "slots": 70})

    def test_read_unknown_id(self):
        with self.assertRaises(KeyError):
            pc.read("nope", pc.drawn_boxes(config()["6.png"]))

    def test_read_box_off_the_edge(self):
        image_id, w, _ = pc.store(sample_bytes("6.png"))
        drawn = pc.drawn_boxes(config()["6.png"])
        drawn["right"] = {part: [w - 10, y, bw, bh] for part, (x, y, bw, bh) in drawn["right"].items()}
        out = pc.read(image_id, drawn)
        self.assertEqual(len(out["regions"]), 70)

    def test_box_dragged_off_the_top_left_reads_nothing(self):
        # a box wholly above / left of the image must not wrap around into the image (negative slicing)
        image_id, _, _ = pc.store(sample_bytes("6.png"))
        drawn = pc.drawn_boxes(config()["6.png"])
        drawn["left"]["item-1"] = [-500, -500, 60, 60]
        out = pc.read(image_id, drawn)
        self.assertEqual(out["read"]["left-1"]["items"][0], "?")

    def test_store_keeps_newest_four(self):
        data = sample_bytes("4.png")
        ids = [pc.store(data)[0] for _ in range(5)]
        with self.assertRaises(KeyError):
            pc.read(ids[0], pc.drawn_boxes(config()["4.png"]))



class PairTest(unittest.TestCase):
    def test_pair_with_crops_of_the_same_screenshot(self):
        import base64
        import cv2
        regions = config()["6.png"]
        image_id, _, _ = pc.store(sample_bytes("6.png"))
        read = pc.read(image_id, pc.drawn_boxes(regions))["read"]
        frame = cv2.imread(os.path.join(SAMPLES, "6.png"))

        def url(key):
            x, y, w, h = regions[f"{key}-portrait"]
            ok, png = cv2.imencode(".png", frame[y:y + h, x:x + w])
            return "data:image/png;base64," + base64.b64encode(png.tobytes()).decode()
        portraits = {f"{side}-{r}": url(f"{half}-{r}") for side, half in (("blue", "left"), ("red", "right")) for r in range(1, 6)}
        players = pc.pair(read, portraits)
        self.assertEqual(len(players), 10)
        for side, half in (("blue", "left"), ("red", "right")):
            for r in range(1, 6):
                self.assertEqual(players[f"{side}-{r}"]["hero"], read[f"{half}-{r}"]["hero"])
                self.assertEqual(players[f"{side}-{r}"]["itemNames"], read[f"{half}-{r}"]["items"])

    def test_pair_skips_bad_portraits(self):
        image_id, _, _ = pc.store(sample_bytes("6.png"))
        read = pc.read(image_id, pc.drawn_boxes(config()["6.png"]))["read"]
        self.assertEqual(pc.pair(read, {"blue-1": "nope", "red-2": 5}), {})

    def test_pair_rejects_bad_read(self):
        for bad in ({"left-1": 3}, None, {"left-1": {"hero": "x", "items": [1, 2]}}):
            with self.assertRaises(ValueError, msg=str(bad)):
                pc.pair(bad, {})


if __name__ == "__main__":
    unittest.main()
