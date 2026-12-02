"""Rehearse the save migrations on a COPY of a snapshot (master prompt phase 1).
    python3 tools/migrate_rehearsal.py snapshot.json [out.json]
Reads the snapshot, runs every pending migration in memory, checks that balances and the
zero-sum ledger are unchanged and that a second run does nothing, and prints a report.
The input file is never written. Give out.json to keep the migrated copy for inspection.
"""
import sys, os, json, copy
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import migrations as MG

src = sys.argv[1]
db = json.load(open(src))
before = MG.balances_snapshot(db)
start = db.get('schema', 0)
ran = MG.run(db)
after = MG.balances_snapshot(db)
again = MG.run(copy.deepcopy(db))
print(json.dumps({'file': src, 'schema_from': start, 'schema_to': db['schema'], 'ran': ran, 'balances_before': before,
                  'balances_after': after, 'unchanged': before == after, 'second_run_noop': again == []}, indent=1))
if len(sys.argv) > 2:
    json.dump(db, open(sys.argv[2], 'w'))
sys.exit(0 if before == after and again == [] else 1)
