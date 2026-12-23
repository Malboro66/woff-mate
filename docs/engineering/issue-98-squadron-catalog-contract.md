# Issue #98 — Squadron catalog-generation contract

Scope: squadron `*.txt` catalog input only. No WoFF source writes, schema
migration, medal catalog changes, or shared SQLite connection-policy changes.

## Admission

1. Enumerate selected `*.txt` files in deterministic filename order.
2. Reject inaccessible, directory, symlink, empty, or unsupported sources.
3. Acquire two identical nonempty observations with the existing bounded
   `StableSnapshotReader` (metadata and digest checks). The whole batch shares
   each wait, so watchdog startup does not slow down with the number of files.
4. Require the encoded shape described below, then decode with the existing
   `unscramble` function, which is unchanged. Reject decoded payloads shorter
   than two bytes.
5. Stage every validated generation before starting the SQLite write batch.
6. Within one SQLite transaction that takes the write lock first, preflight every staged replacement against its
   existing row before writing catalog rows. A nonempty stored BLOB payload
   is retained when the new decoded payload is shorter; reject
   the **entire batch** with `shorter-than-stored`. If an existing non-NULL
   payload has an unsupported storage type, reject with `unsupported-stored`
   rather than overwriting unknown data.

### Encoded shape

After CR and LF are ignored, the whole file must be a sequence of tokens of one
or two uppercase hexadecimal digits, each followed by exactly one separator byte
in `0x80`-`0xFF`.

| Input | Category |
|---|---|
| No bytes other than CR/LF | `empty` |
| Any other byte, an empty token, or a token of three or more digits | `unsupported` |
| Last token has no separator | `truncated` |

This shape was observed in all 504 Scratchpad files of one real installation, in
a read-only check recorded on PR #208 on 2026-10-18. It is an empirical rule, not
a WoFF specification: a different installation or game version could use another
shape, and its batch would be rejected with stored rows retained.

On 2026-12-23 the maintainer ran this cataloger on Windows against the real
`CampaignData\Squadrons` folder and all 517 `*.txt` files were admitted. The
`CampaignData\Scratchpad` folder examined on 2026-10-18 was not present there. At
startup the watchdog therefore looks for `Squadrons` first, inside or beside each
watched folder, and for `Scratchpad` only when no `Squadrons` folder exists.

### Detection limits

A file cut exactly after a separator is lexically valid. It is admitted when it
is first seen, or when it is not shorter than the stored row. The maintainer
delegated this decision on 2026-12-22, and the limit was accepted: the issue is
P3, no runtime code read `squadrons.raw_data` when it was filed, and closing the
gap needs a record grammar that is not known. This is not merge approval.

Two decoded bytes are a deliberately minimal **provisional** validity floor,
not a reverse-engineered squadron record schema. We cannot identify every
longer, stable but semantically truncated file without independently verified Scratchpad format
markers, length, or checksum. The retained-length guard rejects the concrete
shorter-than-previously-stored case, but does **not** prove completeness for a
first-seen record or one that stays the same length or grows. Legitimately
shorter fresh generations are conservatively rejected until an independently
verified real-format criterion allows them. Never represent this as complete
source-level truncation detection.

## Persistence / errors

- An empty directory is a no-op, never a delete instruction.
- The folder and the names, sizes and modification times of the last committed
  batch are kept as one SHA-256 digest in `meta`, written in the same
  transaction. A start that finds the same digest, and a stored payload for every
  file, reads no file. A rejected batch is not remembered. Two changes are not
  noticed: a file rewritten with the same size **and** the same modification
  time, and a stored payload altered directly in the database.
- An invalid member rejects the **whole selected batch**. Existing rows and
  other valid candidates remain unchanged.
- Once staged, the existing-row length/type preflight runs before any
  INSERT/UPDATE statements within the same SQLite transaction. A rejected
  member rolls back the full batch without changing any catalog rows.
  An SQL error also rolls back all candidates.
- An unchanged row is not rewritten on replay (`ON CONFLICT DO UPDATE WHERE`).
- One bounded warning/error records the **category only** (empty, truncated,
  shorter-than-stored, unsupported-stored, unsupported, unsupported-name,
  unsupported-file, inaccessible,
  changed-generation, timeout, sqlite-read or sqlite-write).
  It does not include paths, source names, original bytes or payload content.
- A later successful run may apply data after a rejection; rejected input
  itself is never persisted.

## Boundaries and evidence

- `EVAL-CATALOG-STABILITY-001`: synthetic empty, malformed/short, mutation,
  truncate, inaccessible and batch-rejection tests.
- `EVAL-CATALOG-STABILITY-002`: synthetic stable update, replay, batch
  success and SQL rollback tests.
- Connections and locks belong to `DatabaseManager` (Issue #29).
- Payloads are stored as BLOB since schema 3.6 (Issue #46).
- Neither of these issues is implicitly completed by #98.
