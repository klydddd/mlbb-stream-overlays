// Full-size player photos for the MVP screen, in IndexedDB (localStorage only has room for the
// 600 px copies, js/playerPhotos.js). A full-size copy is keyed by photoKey(its 600 px data URL), so
// it follows the photo when it moves slot (team switch, hero swap) and stops matching once the
// photo is replaced or cleared. mvp.html keeps the photo it shows under SHOWN_KEY.
const DB = "player-photos-full";
const STORE = "photos";
export const SHOWN_KEY = "mvp-shown";

// FNV-1a over the data URL: same photo, same key on every device (no crypto.subtle: tablets on
// a LAN address aren't a secure context)
export function photoKey(dataUrl) {
  const s = String(dataUrl || "");
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return `${s.length}-${(h >>> 0).toString(36)}`;
}

function open() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function run(mode, fn) {
  const db = await open();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const out = fn(tx.objectStore(STORE));
    tx.oncomplete = () => {
      db.close();
      resolve(out?.result);
    };
    tx.onerror = () => {
      db.close();
      reject(tx.error);
    };
  });
}

export const getPhoto = (key) => run("readonly", (store) => store.get(key));
export const setPhoto = (key, value) => run("readwrite", (store) => (value ? store.put(value, key) : store.delete(key)));

// controller.html after an upload: keep the full-size copy, drop the ones no slot uses any more
export async function keepFullPhoto(small, big) {
  const used = new Set([photoKey(small)]);
  for (let n = 1; n <= 10; n++) {
    const p = localStorage.getItem(`player-photo-${n}`);
    if (p) used.add(photoKey(p));
  }
  await setPhoto(photoKey(small), big);
  await run("readwrite", (store) => {
    store.getAllKeys().onsuccess = (e) => {
      for (const key of e.target.result) if (key !== SHOWN_KEY && !used.has(key)) store.delete(key);
    };
  });
}
