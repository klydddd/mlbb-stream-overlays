// Controller UI for the one-hero-per-draft rule (js/draftRules.js).
// When a taken hero is entered, nothing is saved or sent to the display: the input goes back to
// what the slot had, flashes red, and a short message names the hero.
import { isTaken } from "./draftRules.js";
import { toast } from "./toast.js";

const getItem = (k) => localStorage.getItem(k);

export function heroIsTaken(name, slotKey) {
  return isTaken(getItem, name, slotKey);
}

export function rejectTakenHero(input, slotKey, name) {
  input.value = getItem(slotKey) || "";
  input.classList.remove("slot-taken");
  void input.offsetWidth; // restart the flash if it's already running
  input.classList.add("slot-taken");
  setTimeout(() => input.classList.remove("slot-taken"), 900);
  toast(`${name.trim().toUpperCase()} IS ALREADY PICKED OR BANNED`, "warn");
}
