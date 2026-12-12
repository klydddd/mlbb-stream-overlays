// Supabase REST calls for the draft hero stats (tables: tournaments, games, settings) and the
// game timelines recorded by backend/ingame_stats_bot.py (table game_timelines).
// The key is the project's publishable key: safe to ship in the page. Row Level Security limits
// it to reading everything, adding tournaments, logging/deleting games and setting the active tournament.
export const SUPABASE_URL = "https://yuizoxltxussbzmcipvi.supabase.co";
const SUPABASE_KEY = "sb_publishable_RD8jt8IbUoIeK5OEyKeOgw_Ur4ceIYe";
const TIMEOUT_MS = 8000;

async function rest(path, { method = "GET", body, prefer } = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    const headers = { apikey: SUPABASE_KEY, "Content-Type": "application/json" };
    if (prefer) headers.Prefer = prefer;
    const res = await fetch(`${SUPABASE_URL}/rest/v1/${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: ctrl.signal,
    });
    const text = await res.text();
    if (!res.ok) throw new Error(`Supabase ${method} ${path}: ${res.status} ${text}`);
    return text ? JSON.parse(text) : null;
  } finally {
    clearTimeout(timer);
  }
}

export async function listTournaments() {
  return rest("tournaments?select=id,name,created_at&order=created_at.desc");
}

export async function createTournament(name) {
  const rows = await rest("tournaments", { method: "POST", body: { name }, prefer: "return=representation" });
  return rows[0];
}

export async function getActiveTournamentId() {
  const rows = await rest("settings?select=active_tournament_id&id=eq.1");
  return rows[0]?.active_tournament_id || null;
}

export async function setActiveTournament(id) {
  await rest("settings?id=eq.1", { method: "PATCH", body: { active_tournament_id: id, updated_at: new Date().toISOString() } });
}

export async function listGames(tournamentId) {
  return rest(`games?select=id,winner,blue_picks,red_picks,bans,created_at&tournament_id=eq.${encodeURIComponent(tournamentId)}`);
}

// Count only: asks Supabase for the total (Content-Range) instead of downloading every game.
export async function countGames(tournamentId) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(`${SUPABASE_URL}/rest/v1/games?select=id&tournament_id=eq.${encodeURIComponent(tournamentId)}`, {
      method: "HEAD",
      headers: { apikey: SUPABASE_KEY, Prefer: "count=exact", Range: "0-0" },
      signal: ctrl.signal,
    });
    const total = Number((res.headers.get("content-range") || "").split("/")[1]);
    if (!res.ok && res.status !== 206) throw new Error(`Supabase count: ${res.status}`);
    if (Number.isFinite(total)) return total;
    return (await listGames(tournamentId)).length; // header not exposed: fall back
  } finally {
    clearTimeout(timer);
  }
}

export async function latestGame(tournamentId) {
  const rows = await rest(`games?select=id,winner&tournament_id=eq.${encodeURIComponent(tournamentId)}&order=created_at.desc,id.desc&limit=1`);
  return rows[0] || null;
}

export async function logGame(tournamentId, record) {
  const rows = await rest("games", { method: "POST", body: { ...record, tournament_id: tournamentId }, prefer: "return=representation" });
  return rows[0];
}

// The newest finished game timeline of a tournament (postgame.html), with its logged game's winner when linked.
export async function latestTimeline(tournamentId) {
  const rows = await rest(`game_timelines?select=*,games(winner)&tournament_id=eq.${encodeURIComponent(tournamentId)}`
    + "&status=eq.final&order=ended_at.desc&limit=1");
  return rows[0] || null;
}

// review.html: a tournament's recorded games, newest first, without the heavy columns.
export async function listTimelines(tournamentId) {
  return rest(`game_timelines?select=id,status,started_at,duration_s,partial,games(winner,blue_team,red_team)`
    + `&tournament_id=eq.${encodeURIComponent(tournamentId)}&order=started_at.desc`);
}

export async function getTimeline(id) {
  const rows = await rest(`game_timelines?select=*,games(winner,blue_team,red_team)&id=eq.${encodeURIComponent(id)}`);
  return rows[0] || null;
}

// Ties the bot's newest finished timeline (ended in the last 15 minutes, not linked yet) to a logged game.
export async function linkLatestTimeline(tournamentId, gameId) {
  const since = new Date(Date.now() - 15 * 60 * 1000).toISOString();
  const rows = await rest(`game_timelines?select=id&tournament_id=eq.${encodeURIComponent(tournamentId)}`
    + `&status=eq.final&game_id=is.null&ended_at=gte.${encodeURIComponent(since)}&order=ended_at.desc&limit=1`);
  if (!rows[0]) return false;
  await rest(`game_timelines?id=eq.${encodeURIComponent(rows[0].id)}`, { method: "PATCH", body: { game_id: gameId } });
  return true;
}

export async function deleteGame(id) {
  await rest(`games?id=eq.${encodeURIComponent(id)}`, { method: "DELETE" });
}
