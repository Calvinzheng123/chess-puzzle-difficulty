# Local data controls

Run only on a trusted device with a single API process on loopback. Named profiles separate histories in normal use. Anyone who can reach the API can access profiles. SQLite and JSON exports contain personal data in plaintext. Secure the device and backups. No personal games are sent to AI services. Provider requests leave the device only for account actions. Keep access logging disabled, including on reverse proxies.

Use Connected Accounts to export private data. The export includes original PGNs, analysis, practice history and account metadata. It omits keychain secrets. Disconnect to stop sync and revoke Lichess access. Confirm deletion separately to delete imports linked to that account. Remove PGNs handles manual uploads. Retention applies an immediate age cutoff using import time. It does not schedule a recurring purge. Linked positions, mistakes, recommendation links and mixed exercises cascade on deletion. Existing native outcomes and impression records remain. Exports and backups require separate management.

Never commit private exports. Keep private material in private/ or exports/ and outside Docker build inputs. Use only synthetic or public fixtures in tests. No application password or service token belongs in .env.example.

