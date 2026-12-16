# Local accounts and experiment storage

`run_lab.cmd` starts FastAPI and applies SQLite migrations before accepting requests. The default file is `data/mac_lab.sqlite3`. Set `MAC_DATABASE` to an absolute path to use a different file. Keep this file and any SQLite sidecars private. The release archive carries the schema and migration code with an empty initial account store.

On port 8000 the app keeps the original session cookie name. On alternate ports it uses a port-specific name, so logging into a second copy or signing out of it leaves the first copy’s session intact in the same browser. After upgrading a copy on an alternate port, sign in again to resume registered account history.

| Record | Persistence and access |
|---|---|
| Account | Email, display name, password salt and scrypt digest. Password verification uses constant-time digest comparison. |
| Registered session | SHA-256 digest of a random opaque cookie and an eight-hour expiry. The account session survives a server restart and logout revokes it. |
| Examiner session | In-memory session. Terminal guest recordings are archived under a hash-derived owner and remain available during the session. Logout, expiry, and server restart remove guest archives. |
| Run history | Completed and explicitly stopped runs are archived with their original frames, config, events and result snapshot. Registered history survives restart. Ready, running, paused and failed runs remain in memory. Reset discards the old trace and uses the original driving model. |
| Saved configuration | Validated `RunConfig`, with a name unique within its owner. Load it into the lab for a new run. |

The API derives ownership from the cookie. Out-of-scope run IDs return 404. The session is HttpOnly and SameSite=Strict, and the local boundary checks Origin on mutations. The server binds to loopback. Password hashing uses Python's scrypt with `N=131072`, `r=8`, `p=1`, a unique salt and a concurrent hash cap. [Password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) · [Session management guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)

Back up the database with the server stopped or through SQLite's backup API. A new database begins at the recorded `PRAGMA user_version` and migrations execute inside a write transaction. The server rejects a database created by a newer schema version. Account recovery, email verification, encrypted storage and public deployment are outside this local application.

Schema version 2 stores new archive frames in independently compressed chunks of 250. Frame pages and SSE decode the required chunks. JSON and CSV downloads stream archived chunks from a read transaction. Version 1 archives remain readable using their original snapshot representation. A terminal archive releases its active registry slot when a new run needs it, while open streams keep their own terminal snapshot. The limit for live and prepared experiments still applies.
