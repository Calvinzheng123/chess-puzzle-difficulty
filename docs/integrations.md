# Importing chess history

Use **Settings → New real profile** on the trusted local machine. Choose **Connected Accounts**. The user's selected identity is a label. It does not grant exclusive access to the local API.

## Completed PGNs

Drop a file or paste completed standard games with matching header and movetext results. Match one player by comma-separated aliases or explicitly choose a color. The color and metadata corrections apply to every game in the upload. Split batches if colors or corrections differ. Choose OTB classical only for games that match that description. The importer preserves original text, stores corrected metadata separately and reports duplicates and errors. It checks legal moves with python-chess. It cannot independently verify that a manually supplied result is truthful. Never import games in progress.

## Public accounts

Choose a platform and enter a username. Confirm consent, connect the public profile, choose sync options, then **Sync now**. Public lookup does not verify ownership. Inspect the job totals and errors before using the profile. The [Chess.com PubAPI](https://support.chess.com/en/articles/9650547-what-is-the-pubapi-and-how-do-i-use-it) adapter reads profile, stats and monthly game archives. No Chess.com private puzzle history is requested. The [Lichess API](https://lichess.org/api) adapter reads a public profile and completed standard game exports. Filters depend on the platform. New activity uses the prior successful unfiltered sync with a day of overlap. Choose an explicit range or all games to backfill after limited imports or delays.

## Lichess private puzzle activity

Run natively with an OS keyring and use the exact loopback host in .env.example. Export LICHESS_CLIENT_ID and LICHESS_REDIRECT_URI to override the defaults chesssense-local and http://127.0.0.1:5173/api/lichess/callback. Use **Connect Lichess**, review puzzle:read on Lichess and return to Connected Accounts to start synchronization. OAuth uses state and PKCE S256. Authorization must finish within ten minutes in the same browser. The token is held by the OS credential store. Expired access requires reconnecting. Headless containers typically lack a supported keyring. Game filters do not constrain puzzle history. The [activity endpoint](https://lichess.org/api#tag/Puzzles/operation/apiPuzzleActivity) is paged separately and includes puzzles outside the installed catalog.

See [provider validation](integration_validation.md) for limited public checks. Tests substitute HTTP and keychain responses for private activity. Live authorization and revocation remain unverified. Never paste tokens into the app or chat.
