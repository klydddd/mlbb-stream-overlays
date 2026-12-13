// The draft's hero art (Assets/HeroPick, as in js/hero.js) and display name for a hero slug the
// post-match reader recognised (backend/icon_match.py). hero.js can't be imported here (it touches
// the draft page's DOM on load), so the few file names and names that don't follow the slug are listed.
// Only slugs in iconManifest.js become a path: rows and messages are untrusted.
import { HERO_ICONS } from "./iconManifest.js?v=1";

const FILE = { "chang-e": "change", "luo-yi": "luo_yi", "popol-and-kupa": "popol_and_kupa", "x-borg": "x.borg",
  "yi-sun-shin": "yi_sun_shin", "yu-zhong": "yuzhong" };
const NAME = { "chang-e": "Chang'e", "x-borg": "X.Borg", "popol-and-kupa": "Popol and Kupa", "yi-sun-shin": "Yi Sun-shin",
  "lapu-lapu": "Lapu-Lapu" };
const title = (slug) => slug.split("-").map((w) => w[0].toUpperCase() + w.slice(1)).join(" ");

export function heroPick(slug) {
  if (!HERO_ICONS.has(slug)) return null;
  return { name: NAME[slug] ?? title(slug), img: `Assets/HeroPick/${FILE[slug] ?? slug}.png` };
}
