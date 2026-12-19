# Data dictionary

[The Lichess open database](https://database.lichess.org/#puzzles) distributes its exports under CC0. The repository includes a 256-row subset with five columns. No human solve attempts are bundled.

| Object | Fields and semantics |
|---|---|
| Puzzle | PuzzleId as case-sensitive text preserving leading zeros, FEN before setup, Moves in UCI including setup, integer Rating, space-delimited Themes. Parquet includes sample_seed |
| profiles | (player, source) key, initial_elo for replay, elo for current display |
| skills | (player, source, theme) key, Elo, attempts, solved count |
| interactions | event_id tie breaker, player, source, puzzle, presented_at, attempted_at completion in UTC, solved, puzzle_rating, elo_before, elo_after, themes_before JSON, session_id, duration seconds, hints and tries |
| simulation_truth | Synthetic identifier, scenario and starting latent parameters. No training join |
| sessions | ID, player, source, creation time |
| impressions | ID, session, player, source, puzzle, created, algorithm, version, position, sources, score, probability, optional outcome |
| games | One per started impression. Server position, ply, status, last move, hints and terminal feedback |
| actions | Per-game idempotency key and response |
| reviews | Player, source, puzzle, last_at, next_at, streak, total and most recent outcome |

All new source keys use real or simulated. The app's demo interactions remain in simulated, including manual demo practice. Never use the app database as a controlled simulation run. Use a separate database per experimental configuration. The Elo command line can still record untimed practice. Historical rows without presentation times use event time, so only pre-presentation logs with known timestamps are appropriate for strict prospective studies.

Schema upgrades use additive SQLite columns. A complete catalog version must be retained with histories. Training verifies puzzle rating and tracked motifs against event snapshots. The exact feature list and event/feature fingerprint are in [solve.json](../reports/dev/solve.json). The developer catalog and user databases are ignored by Git.


## Extension tables

| Table | Grain and purpose |
|---|---|
| schema_versions | Applied numbered migrations |
| practice_events | Timestamped recommendation, display, first action, moves, hints, skip, completion and review events with request deduplication |
| connected_accounts | Player, provider, identity, public or verified link, provider ratings, sync state and expiry |
| sync_jobs, retention | Per-account progress and profile import-age preference |
| history_games | Completed provider or manual game with player side, raw PGN, normalized headers, clocks, moves, dates and deduplication key |
| external_puzzle_attempts | Provider puzzle activity with attempt and import times, independent of catalog membership |
| analysis_jobs | Status, mode, processed turns, total and error per historical game |
| game_positions, mistakes | Player turn, engine details, PV evidence, clock, phase, score change, severity and confidence |
| recommendation_links | Historical position and similarity linked to a generated impression |
| calculations | Issued position, server reference, timer and optional submission grade |

Native impressions keep prediction creation time as the model replay cutoff. The actual presentation event is puzzle_displayed. Elapsed practice time uses that event. Only completed native attempts update Elo. Historical provider dates may have partial precision. Use import timestamps for availability and exclude ambiguous dates from strict longitudinal analyses.


Migration 6 adds preparation (real profile and JSON tournament settings), plan_days (profile and date with activity, rationale and manual completion), and assessment_pool (profile, puzzle, matched slot and issued calculation). The additive interactions.decision_at column holds the feature cutoff and presented_at holds display time for newly recorded API practice. See [decision timing](architecture.md).
