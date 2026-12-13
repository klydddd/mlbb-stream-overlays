import os
import tempfile
import unittest

from fetch_icons import hero_files, install_from, item_files, manifest_js, slug

HERO_HTML = """
<td><span typeof="mw:File"><a href="/wiki/Miya" title="Miya"><img alt="Hero011-icon"
 src="https://static.wikia.nocookie.net/x/50" width="50" height="50" class="mw-file-element"
 data-image-name="Hero011-icon.png" data-image-key="Hero011-icon.png" /></a></span></td>
<td><b>Miya,</b> the Moonlight Archer</td>
<td><span typeof="mw:File"><a href="/wiki/Chang%27e" title="Chang&#039;e"><img alt="Hero1021-icon"
 data-image-name="Hero1021-icon.png" /></a></span></td>
<td><span typeof="mw:File"><a href="/wiki/Miya" title="Miya"><img data-image-name="Hero011-icon.png" /></a></span></td>
"""


class SlugTest(unittest.TestCase):
    def test_slugs(self):
        self.assertEqual(slug("Berserker's_Fury.png"), "berserker-s-fury")
        self.assertEqual(slug("Miya"), "miya")
        self.assertEqual(slug("Chang'e"), "chang-e")
        self.assertEqual(slug("X.Borg"), "x-borg")


class ParseTest(unittest.TestCase):
    def test_hero_files(self):
        self.assertEqual(hero_files(HERO_HTML), {"Miya": "Hero011-icon.png", "Chang'e": "Hero1021-icon.png"})

    def test_item_files_drop_hero_icons(self):
        self.assertEqual(item_files(["Malefic_Gun.png", "Hero1121-icon.png", "Boots.png"]),
                         ["Malefic_Gun.png", "Boots.png"])

    def test_manifest_js(self):
        js = manifest_js(["miya"], ["boots"])
        self.assertIn('new Set(["miya"])', js)
        self.assertIn('new Set(["boots"])', js)
        self.assertIn("Assets/icons/items/", js)
        self.assertIn("Assets/icons/heroes/", js)


class InstallFromTest(unittest.TestCase):
    def test_copies_saved_files_by_wiki_name(self):
        src, dest = tempfile.mkdtemp(), tempfile.mkdtemp()
        for f in ["Hero011-icon.png", "Malefic Gun.png", "mlbb-icons__Boots.png", "unrelated.png"]:
            with open(os.path.join(src, f), "wb") as out:
                out.write(f.encode())
        os.makedirs(os.path.join(dest, "items"))
        with open(os.path.join(dest, "items", "old-item.png"), "wb") as out:
            out.write(b"x")
        heroes, items = install_from(src, {"Miya": "Hero011-icon.png", "Layla": "Hero021-icon.png"},
                                     ["Malefic_Gun.png", "Boots.png"], dest)
        self.assertEqual(heroes, ["miya"])
        self.assertEqual(items, ["boots", "malefic-gun"])
        with open(os.path.join(dest, "heroes", "miya.png"), "rb") as f:
            self.assertEqual(f.read(), b"Hero011-icon.png")
        self.assertEqual(sorted(os.listdir(os.path.join(dest, "items"))), ["boots.png", "malefic-gun.png"])


if __name__ == "__main__":
    unittest.main()
