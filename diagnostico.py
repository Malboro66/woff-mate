#!/usr/bin/env python3
"""
diagnostico.py — Auditoria da Base de Dados WoFF
══════════════════════════════════════════════════════════════════
Correr: python diagnostico.py
══════════════════════════════════════════════════════════════════
"""
import os
import sqlite3
import sys

from woff.story_summary import story_lines

# Ajusta se o teu config.json estiver noutro sítio
DB_PATH = os.path.expanduser("~/Documents/WoFFBase/woff_data.db")
if not os.path.exists(DB_PATH):
    DB_PATH = "woff_data.db"  # fallback

if not os.path.exists(DB_PATH):
    print(f"[ERROR] Database not found: {DB_PATH}")
    sys.exit(1)

print(f"📊 Auditing: {DB_PATH}\n")
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
c = conn.cursor()

# ── 1. PILOTOS ──
print("═" * 60)
print("1. TABLE: pilots")
print("─" * 60)
c.execute("SELECT id, name, squadron, status, missions, skill, killsCount FROM pilots")
pilots = c.fetchall()
if not pilots:
    print("  ⚠ No pilot found!")
else:
    for p in pilots:
        print(f"  ID={p['id']} | Name={p['name']} | Squadron={p['squadron']} | "
              f"Status={p['status']} | Missions={p['missions']} | "
              f"Skill={p['skill']} | Kills={p['killsCount']}")

# ── 2. MISSÕES ──
print("\n" + "═" * 60)
print("2. TABLE: missions (latest 5)")
print("─" * 60)
c.execute("SELECT id, pilotId, date, time, missionType, aircraft, squadron FROM missions ORDER BY date DESC, time DESC LIMIT 5")
missions = c.fetchall()
if not missions:
    print("  ⚠ No mission found!")
else:
    for m in missions:
        print(f"  ID={m['id']} | pilotId={m['pilotId']} | Date={m['date']} {m['time']} | "
              f"Type={m['missionType']} | Aircraft={m['aircraft']} | Sqn={m['squadron']}")

# ── 3. VERIFICAR COERÊNCIA pilotId ──
print("\n" + "═" * 60)
print("3. CONSISTENCY: Orphan missions (pilotId missing from pilots)")
print("─" * 60)
c.execute("""
    SELECT m.id, m.pilotId, m.date
    FROM missions m
    LEFT JOIN pilots p ON m.pilotId = p.id
    WHERE p.id IS NULL
""")
orphans = c.fetchall()
if orphans:
    print(f"  ⚠ {len(orphans)} missions with an invalid pilotId!")
    for o in orphans:
        print(f"    Mission {o['id']} → pilotId={o['pilotId']} ({o['date']})")
else:
    print("  ✓ Every mission has a valid pilot.")

# ── 4. RPG STATS ──
print("\n" + "═" * 60)
print("4. TABLE: pilot_rpg_stats")
print("─" * 60)
c.execute("SELECT pilotId, fatigue, morale, stress, last_updated FROM pilot_rpg_stats")
rpg = c.fetchall()
if not rpg:
    print("  ⚠ No RPG stats calculated!")
else:
    for r in rpg:
        print(f"  pilotId={r['pilotId']} | Fatigue={r['fatigue']} | Morale={r['morale']} | "
              f"Stress={r['stress']} | Updated={r['last_updated']}")

# A career with a squadron story shows it on screen in place of the values above.
c.execute("SELECT id FROM pilots ORDER BY id")
for p in c.fetchall():
    story = story_lines(conn, p['id'])
    if story is not None:
        print(f"  Squadron story of pilotId={p['id']}")
        for caption, words in story:
            print(f"    {caption}: {words}")

# ── 5. DIÁRIO ──
print("\n" + "═" * 60)
print("5. TABLE: diary_entries (latest 10)")
print("─" * 60)
c.execute("SELECT id, pilotId, missionId, entry_date, narrative FROM diary_entries ORDER BY entry_date DESC LIMIT 10")
diary = c.fetchall()
if not diary:
    print("  ⚠ No diary entry!")
else:
    for d in diary:
        prefix = "[MISSION]" if d['missionId'] else "[EVENT]"
        print(f"  {prefix} {d['entry_date']} | pilotId={d['pilotId']}")
        print(f"    {d['narrative'][:80]}...")

# ── 6. WINGMEN ──
print("\n" + "═" * 60)
print("6. TABLE: squad_members (wingmen)")
print("─" * 60)
c.execute("SELECT pilotId, rank, fName, sName, status FROM squad_members LIMIT 10")
wingmen = c.fetchall()
if not wingmen:
    print("  ⚠ No wingman in the database!")
else:
    for w in wingmen:
        print(f"  pilotId={w['pilotId']} | {w['rank']} {w['fName']} {w['sName']} ({w['status']})")

# ── 7. RESUMO DE IDs ──
print("\n" + "═" * 60)
print("7. SUMMARY OF IDs IN THE DATABASE")
print("─" * 60)
c.execute("SELECT id, name, source_file FROM pilots")
for p in c.fetchall():
    print(f"  Pilot: id={p['id']} | name='{p['name']}' | file='{p['source_file']}'")

conn.close()
print("\n" + "═" * 60)
print("END OF DIAGNOSTICS")
