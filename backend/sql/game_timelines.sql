-- Game timelines recorded by ingame_stats_bot.py (backend/game_recorder.py + supabase_client.py).
-- Run once in the Supabase SQL editor of the mlbb-stream-overlays project.
-- tournaments.id is uuid and games.id is an integer (checked 2026-12-13), so game_id is bigint.
create table public.game_timelines (
  id uuid primary key,
  tournament_id uuid references public.tournaments(id) on delete cascade,
  game_id bigint references public.games(id) on delete set null,
  status text not null check (status in ('live', 'final')),
  partial boolean not null default false,
  started_at timestamptz not null,
  ended_at timestamptz,
  duration_s int,
  samples jsonb not null default '[]',
  events jsonb not null default '[]',
  final jsonb
);
create index game_timelines_tournament_ended on public.game_timelines (tournament_id, ended_at desc);

alter table public.game_timelines enable row level security;
create policy "read timelines" on public.game_timelines for select using (true);
create policy "add timelines" on public.game_timelines for insert with check (true);
create policy "update timelines" on public.game_timelines for update using (true) with check (true);
