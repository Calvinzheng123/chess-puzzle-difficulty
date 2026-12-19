# Architecture and operation

One Python application owns data access, chess rules, ranking and model inference. React uses JSON over HTTP. The built demo mounts FastAPI at /api on the same origin. Development uses Vite’s /api proxy. No browser code receives the puzzle catalog. Docker uses nginx and the same API prefix.

## Data boundaries

DuckDB validates catalog fields, writes a seeded Parquet sample and aggregates distributions. SQLite stores mutable profiles and append-only outcomes. Keeping them separate avoids a database server and permits replay from a frozen catalog and exported database. The original difficulty pipeline independently sanitizes training inputs.

The application precomputes static features and builds an index on startup. A saved experiment index includes its ID mapping and can be reloaded locally with joblib. Rebuilding on startup avoids silently reusing stale vectors when the catalog changes. For a large catalog this startup cost matters. Rating and thematic posting lists use binary search. Both nearest-neighbor options are exact searches and still perform linear vector work. The default fixture limits startup time.

## Request lifecycle

1. A profile and session scope all queries to a source. The recommendation service reconstructs user state from completed events, generates a slate and stores each returned item as an impression. A delivered slate is not proof of a screen view.
2. A unique impression creates at most one game. The server plays the setup move and returns a FEN. Only legal client UCI moves are accepted. On a correct move it plays the recorded reply. A legal off-line move ends the attempt unless it immediately checkmates. Other equivalent winning lines require engine adjudication and are unsupported.
3. POST moves and hints require request_id and the current ply. Retry exactly the same action with the same key. A SQLite immediate transaction serializes actions. Results, Elo updates, impression outcomes, scheduling and the cached response commit together. Stale new actions receive 409. An invalid move receives 422. A hint reveals the source square. Skips record a separate event and leave skill, review scheduling and solve labels unchanged. Older stored outcomes are preserved.
4. After completion the review endpoint provides the recorded variation and each FEN, even for an alternative mate. The training queue refreshes after a slate. A new mode starts another session.

## API reference

Inspect the interactive schemas at /api/docs in the demo or /docs on the separate API. Paths below omit the proxy prefix.

| Request | Purpose |
|---|---|
| GET /health, GET /models/metrics | Runtime model availability and file-based experiment results |
| POST /users, GET /users | Create or reuse a named local profile, list profiles |
| POST /sessions | Send player, source and optional starting rating to get a session ID |
| GET /users/{player}/profile, /statistics, /reviews | Supply source=real or source=simulated |
| GET /users/{player}/recommendations | Supply session and source. Optional algorithm, mode, target, diversity, exploration, spaced, size and analysis |
| POST /attempts | Send impression |
| POST /attempts/{id}/moves | Send request_id, ply and uci. The string skip ends an attempt |
| POST /attempts/{id}/hints | Send request_id and ply |
| GET /attempts/{id}/review | Completed game only |

## Limits

Single trusted machine, named profiles without authentication, one SQLite writer, no public exposure. Profile and game IDs are not access controls. An open tab may hold a stale slate if another tab is active. Analytics reads scale with player history. Large installations would need a snapshot strategy. Do not load joblib files from untrusted sources.


## Local extension

```mermaid
flowchart LR
    P[Completed PGN] --> I[Validation and deduplication]
    A[Public game exports] --> I
    I --> G[(Historical games)]
    G --> S[Local Stockfish]
    S --> E[Turn evidence]
    E --> M[Mixed practice]
    E --> H[As-of profile]
    L[OAuth puzzle history] --> H
    T[Native outcomes] --> H
    H --> C[Candidate generation]
    E --> V[Geometry and motifs]
    V --> C
    C --> R[Normalized ranking and MMR]
    R --> D[Display events]
    D --> T
```

The single-process API registers imports, game review and calculation routes alongside native training. See /api/docs under the built demo for the complete schema. Dynamic training requests one new item at a time, excludes prior displays in the session and uses up to five recent items for diversity. Explorer requests are separate. Background jobs commit incrementally and become interrupted on process restart. Resume from Connected Accounts or My Games. Only persisted completed games and server-selected training items are eligible for engine searches.


## Decision and observation times

An impression stores the ranking decision time shared by the batch. New interactions use decision_at as the cutoff for model reconstruction and presented_at for the actual first display. The legacy replay field shown remains the decision cutoff. For existing rows without decision_at, replay falls back to the old presented_at value and then the event time. No historical rows are rewritten. The practice event stream records display, first interaction, first legal submitted move and completion separately. Dynamic MMR computes only the first choice with the original slate constraints. Unseen items and skips produce no training outcome.

Training Plan persists local schedules through /preparation/{player}. The assessment pool reserves up to four weekly sets on explicit opt-in. Reserved IDs are removed from ordinary candidate pools. Weekly grades live in calculations. Enrollment, schedule and progress are profile-specific.

Compose waits for the backend health endpoint to answer before starting nginx. A local isolated two-container check used an internal network, no published ports and a disposable database. An initial run returned 502 during startup. After adding the health dependency, the first proxied health request and frontend HTML request both succeeded.
