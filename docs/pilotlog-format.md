# PilotLog record format

This document describes only the layouts established by sanitized samples derived
from three PilotLog files. The original files are not fixtures and were not
inspected as part of this work.

## Record classification and normalization

PilotLog is semicolon-delimited and begins with a numeric record counter. A
counter is metadata, not a mission, and is ignored wherever it appears. Its
positive value must nevertheless equal the number of physical data records.
Valid claim-confirmation records contribute to that count even though they do
not produce mission objects. A pilot with no missions can contain the counter
`0` followed by this ten-field header:

`Day;Month;Year;Hour;Minute;MissionRegion;MissionBase;Missiontype;AircraftName;Claims`

The header is also metadata and is ignored. Internal empty fields are
significant and are preserved. The fixed mission prefix is classified separately
from the free-form notes tail, so semicolons in notes are reconstructed rather
than mistaken for additional layout fields. If a physical line ends in a
semicolon, splitting it creates one final empty field; only that one field is
removed. Consequently, a verified mission has 21 raw fields when it has a
terminal semicolon and 20 logical fields after normalization. It also has 20
logical fields when no terminal semicolon is present.

Before a mission object is created, claim confirmations and metadata are
identified, and the fixed mission prefix and date/time are validated. A record
is then classified as a verified mission, incomplete, or malformed. One
rejected line does not prevent later lines from being processed.

## Verified 20-field mission layout

“High” confidence below means the position and use are demonstrated by every
sanitized mission sample. “Observed” means the position and value category are
preserved, but a more specific semantic interpretation has not been verified.
Names intentionally remain generic where the evidence is incomplete.

| Index | Field type | Sanitized example category | Confidence |
| ---: | --- | --- | --- |
| 0 | date component | day with optional `/` | High |
| 1 | date component | month with optional `/` | High |
| 2 | date component | four-digit year | High |
| 3 | time component | hour with optional `h` | High |
| 4 | time component | minute | High |
| 5 | text | region | High |
| 6 | text | base | High |
| 7 | text | mission type | High |
| 8 | text | aircraft display name | High |
| 9 | text, possibly empty | claim-related text, or the exact marker `Died in line of duty` | Observed |
| 10 | text/numeric | duration-like value | Observed |
| 11 | text/numeric | unverified numeric value | Observed |
| 12 | text | aircraft identifier | Observed |
| 13 | text | squadron | High |
| 14 | text | target category | Observed |
| 15 | text | target name/category instance | Observed |
| 16 | coordinate-like text | north/south coordinate | Observed |
| 17 | coordinate-like text | east/west coordinate | Observed |
| 18 | empty or reserved text | empty in real mission samples | High for position; semantics unknown |
| 19 | free-form text | complete mission report and notes | High |

Index 19 is exclusively `notes`, kept whole after all of its semicolon-delimited
fragments have been reconstructed. Only its first 500 characters may decide the
result and the damage flag, as in earlier versions. Indexes 6, 14 and 15 are
stored as the airfield, the target category and the target name of the mission. Index 18 remains independent and is not interpreted as
damage. The verified samples establish no fixed aircraft-damage or pilot-wound
field, so the wound flag is always `False`.

The damage flag is `True` only when the notes start with `Final Status: You ...`
and the next sentence states `Aircraft damaged`, with at most one word before
`damaged` other than `not`, such as `Aircraft lightly damaged, 2 days to repair`. The first
sentence may end with a period or an exclamation mark. This wording was
observed in two real careers. Later text, such as the commander's report, never
sets the flag, because it may describe other airmen. “Aircraft Destroyed” does not
imply death, crash, damage, or wounds.

## Verified-layout priority

The verified layout has priority for every supported mission. Index 18 remains
reserved and independent, while notes are reconstructed from index 19 through
all remaining semicolon-delimited fragments.

An extended-looking record cannot be distinguished safely from a verified
record whose reserved field is non-empty and whose notes contain semicolons.
Field count and flag-like values such as `Damaged`, `Yes`, `No`, or `Wounded`
are not reliable layout markers. Consequently, PilotLog damage and wound flags
are never inferred from field positions.

Future support for an extended layout requires sanitized evidence establishing
its positions or a reliable external format marker. Until then, speculative
automatic extended-layout detection is intentionally disabled.

## Mission results

Result classification is case-insensitive and applies the first matching rule:

1. Index 9 is exactly `Died in line of duty`: `Died in Line of Duty`, or
   `Shot Down — Died in Line of Duty` when the notes also match rule 2.
2. The notes start with `Final Status: You were shot down`: `Shot Down`. This
   does not state whether the pilot survived.
3. The notes start with `Final Status: You landed at your home field`, or, in a two-seater, with
   `Final Status: Your Observer is relieved - you landed back at your home field`:
   `Completed`.
4. The notes start with `Final Status: You landed on the ground - but you never really
   got going` or `Final Status: Still at home field - you never really got going`:
   `Never Got Going`, or rule 7 if the notes contain `crash` before the
   commander's report.
5. The notes contain `killed`: the existing `Shot Down — KIA` label. When the
   notes start with `Final Status:`, only that first sentence is examined, and one that
   opens with `Your Observer` is not about the pilot.
6. The notes start with `Final Status: You were forced to land`:
   `Force-Landed (Friendly Lines)` when that sentence says `within friendly lines`,
   otherwise `Force-Landed`. If the notes contain `crash` before the
   commander's report, rule 7 applies instead. The report opens with `Kommandant Report`
   in a German career, with `C.O. Report` in a British one
   and with `Commandant Report` in a French one.
7. The notes contain `crash` before the commander's report: `Crash Landing — Survived`.
8. The notes start with `Final Status:` in any other words: no result. Neither the result nor the
   diary then says that the pilot landed safely. A `Completed` stored for such a flight by an earlier version stays.
9. Anything else: `Completed`.

The fixed wording was observed in real logs and is matched at fixed
positions, because later report text may describe other airmen. Reimporting a log
corrects stored results, but only the latest mission's diary entry is rewritten, and only while it
still holds the text that WoFF Mate generated: any entry may have been edited by the user. A mission result never changes the pilot's status, which comes only from the Dossier.

## Formation outcome

Three facts are read from the whole report. They were
observed in one real report, and they are stored only for a career with the social RPG:

| Fact | Exact wording |
|---|---|
| Machines that took off | `A total of 3 machines took off successfully.` |
| Machines that landed | `1 machines landed safely!` |
| The formation shot down enemies | `We managed to shoot down some enemy aircraft!` |

A count is unknown when this wording is absent or appears more than once.
The absence of the third sentence proves nothing.

## Claim confirmations and rejected records

The sanitized evidence includes a claim-confirmation record with a verified
minimum structure of 26 fields whose sixth field (index 5) begins with
`Confirmation Received of Claim submitted on:`. The signature is detected
independently of field count and before mission classification. Signature-bearing
records with at least 26 fields never become missions; this permits
semicolons in the free-form claim narrative to create additional fragments.
Signature-bearing records with fewer than 26 fields are logged as truncated and
skipped, so they can never fall through to mission parsing.

The record starts with the date and time of the confirmation. After the signature it
repeats the claim, in the order of PilotClaims: mission date and time, region, base,
mission type, aircraft, a number, enemy aircraft and the player's text, which ends with
`Status : Confirmed`. The parser keeps both dates and times, the aircraft and the enemy
aircraft and the player's words in `confirmations`, stored in `claim_confirmations`. A record without that ending, with
an invalid date, dated before its mission, or without an aircraft gives no confirmation.
It is logged without its text and is not a rejected record. Victory parsing and
the separate claims parser are outside the historical PilotLog format change.

In PilotClaims the same text is field 11: the player's words, `Witnessed by: <witness>` and
`Status : <decision>`. The words may hold semicolons, so the last field with the witness or the decision
closes the text. The seventh field after it is the enemy's unit, and the next two are the nation and name of
its airman. This was seen in two real records of one career.

The separate PilotClaims parser treats confirmation as independent source
evidence. A verified trailing `Confirmed` marker is authoritative positive and
a trailing `Unconfirmed` marker, or a trailing `Status : Rejected`, is
authoritative negative. A victory description without any of these markers has missing confirmation; confirmation-like
text in any other form is unknown. Missing and unknown values remain
non-authoritative and are never promoted through substring matching.

## Victory merge identity and claim-count consistency

Each accepted Claims row receives a `source-v1` identity derived from the
sanitized source basename and its physical record position. Only the SHA-256
digest is persisted; no campaign path or claim text is included. XML victory
records use the same contract with their deterministic document order. A new
position in the same source is a distinct occurrence even when date, minute,
and enemy aircraft are identical. Exact replay resolves the existing stable
row, and richer compatible data fills or corrects that row without changing its
ID or an existing mission association. Poorer or blank fields never erase
richer stored values. An ambiguous cross-source match is reported as
`ambiguous-occurrence` and is not guessed.

Mission `claimsCount` remains source evidence; victory ingestion does not
rewrite it. Observed PilotClaims rows repeat fields 0-8 of their mission in
PilotLog, including its start minute and aircraft. A PilotClaims victory is
therefore associated with the only mission of the pilot that has the same date,
start minute, and aircraft, whichever file is imported first. Two or more such
missions are ambiguous and the victory stays unlinked. PilotLog states no claim
count, so none is required for this rule. Any other unlinked victory, or a
PilotClaims victory without such a mission, is associated only when exactly
one mission for the pilot and canonical date has a positive claim count and a
compatible start time. Existing explicit associations are preserved. When the
stored claim count and associated victory-row count differ, WoFF Mate retains
both records and emits the sanitized `count-mismatch` diagnostic. Merge logs
separately report `inserted`, `updated`, `unchanged`, and `unresolved` outcomes.

Records with too few fields are incomplete. A candidate mission with an invalid
fixed prefix or invalid date/time components is malformed. These records are
skipped without interrupting later valid missions.

Rejection logs contain only safe diagnostics: source filename, line number,
category, logical field count, and a rejection reason. They never contain the
complete source record or its free-form notes.

## Fixture and logging privacy

Regression fixtures must be minimal and sanitized. Do not commit original
PilotLog files, personal names, personal paths, installation paths, raw campaign
identifiers, or other campaign data. Logs follow the same minimization rule and
must not reproduce source lines. Future WoFF versions or layouts remain
unsupported until their positions can be verified without inventing semantics.
