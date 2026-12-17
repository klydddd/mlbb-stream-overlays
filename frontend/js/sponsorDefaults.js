// Event sponsors shown until a controller saves its own list (localStorage "sponsors" missing).
// Plain paths, not data URLs, so they cost no localStorage. Removing them in the controller's
// SPONSOR SLIDESHOW panel saves a list, and from then on that list wins (empty included).
export const DEFAULT_SPONSORS = {
  presented: ["Assets/sponsors/Mountain Dew.png"],
  partner: ["Assets/sponsors/msl.png", "Assets/sponsors/e-project.png"],
};

// The event's own logo. White: waiting.html's header default (gold panel). Dark (label ink): the
// other screens' light strips and slideshows, as a group of its own ("event") right after
// PRESENTED BY. Not a controller list, so it can't be removed there.
export const EVENT_LOGO = "Assets/sponsors/alliance-games-s6.png";
export const EVENT_LOGO_DARK = "Assets/sponsors/alliance-games-s6-dark.png";

export function readSponsors() {
  const raw = localStorage.getItem("sponsors");
  if (raw === null) return DEFAULT_SPONSORS;
  try {
    return JSON.parse(raw) || {};
  } catch (e) {
    return {};
  }
}
