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

