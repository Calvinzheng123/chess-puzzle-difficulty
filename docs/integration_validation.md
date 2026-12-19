# Provider verification

| Boundary | Observed | Remaining |
|---|---|---|
| Chess.com public | Bounded unauthenticated profile and archive requests for hikaru both returned 200 with expected top-level fields | Full production archive import and rate-limit behavior |
| Lichess public | DrNykterstein profile returned 200. One completed standard export included PGN | Other variants, filters and account conditions |
| Lichess private | Mock tests for state checks, token flow, external activity, disconnection and redaction | Live authorization, keychain storage, pagination and revocation |
| PGN | Temporary browser profiles imported completed fixtures. Tests cover duplicates, invalid moves and re-opening a migrated database | Malformed third-party exports and complex clock conventions |

See the [Chess.com public API](https://support.chess.com/en/articles/9650547-what-is-the-pubapi-and-how-do-i-use-it), [Lichess API](https://lichess.org/api), [activity endpoint specification](https://github.com/lichess-org/api/blob/master/doc/specs/tags/puzzles/api-puzzle-activity.yaml) and [activity schema](https://github.com/lichess-org/api/blob/master/doc/specs/schemas/PuzzleActivity.yaml). Private activity requires puzzle:read and returns newline-delimited records with date, win and puzzle details. Chess.com public data does not verify identity. Retry and error-path tests use mocks.

Run make validate-public to opt into the four public reads. It prints schema checks without writing account data. Run make validate-local for a unique disposable database under ignored artifacts/. Use a fresh browser profile at http://127.0.0.1:5173 to isolate browser settings too. Follow [connection instructions](integrations.md) only with the account owner's permission. Verify one limited import, repeat to check duplicates, then test New activity. Disconnect and revoke before discarding the database to avoid leaving OS credentials. Never save callback URLs in reports.
