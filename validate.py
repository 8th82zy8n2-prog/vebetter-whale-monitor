"""Validate one coherent public release, including its immutable archive."""
import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

root = Path('dist')
def read(path):
    return json.loads(path.read_bytes())

def validate():
    s = read(root/'snapshot.json')
    day = root/'history'/s['timestamp'][:10]
    archive = day/'blocks'/str(s['block'])
    if not archive.is_dir():
        archive = day
    anchor = read(archive/'proof.json')['anchor']
    assert anchor['isTrunk'] and anchor['isFinalized']
    assert (anchor['number'], anchor['id']) == (s['block'], s['block_id'])
    assert datetime.fromisoformat(s['timestamp']).timestamp() == anchor['timestamp']
    age = datetime.now(timezone.utc).timestamp() - anchor['timestamp']
    assert 0 <= age <= 4*3600
    manifest = read(archive/'sha256.json')
    assert manifest == read(root/'sha256.json')
    for name, digest in manifest.items():
        assert hashlib.sha256((archive/name).read_bytes()).hexdigest() == digest
        if name != 'proof.json':
            assert (archive/name).read_bytes() == (root/name).read_bytes()
    rows = s['rows']
    assert len(rows) == len({r['address'].lower() for r in rows}) == 1000
    assert rows == sorted(rows,key=lambda r:(-int(r['combined_raw']),r['address']))
    with (root/'snapshot.csv').open() as f:
        csvrows = list(csv.DictReader(f))
    assert len(csvrows) == 1000 and s['decimals'] == 18
    for rank,(r,line) in enumerate(zip(rows,csvrows),1):
        assert rank == r['rank'] == int(line['rank'])
        assert (line['address'],line['block_id']) == (r['address'],s['block_id'])
        for key in ('b3tr','vot3','combined'):
            assert Decimal(line[key]) == Decimal(r[key+'_raw']).scaleb(-18)
    a = read(root/'analysis.json')
    assert {w['days'] for w in a['windows']} >= {1,7,30}
    assert all(w['block'] < s['block'] and all(r['address'] in w['changes_raw'] for r in rows) for w in a['windows'])
    assert a['distribution']['raw']['n'] == 1000
    assert s['block_id'] in (root/'summary.md').read_text()

def status(error):
    s = read(root/'snapshot.json')
    file = root/'status.json'
    prior = read(file) if file.exists() else {}
    now = datetime.now(timezone.utc).isoformat()
    data = dict(last_attempt=now,last_success=prior.get('last_success') if error else now,
                status='failed' if error else 'ok',block=s['block'],block_id=s['block_id'],
                blockchain_timestamp=s['timestamp'],quality=s['quality'],addresses=len(s['rows']),error=error)
    file.write_text(json.dumps(data,indent=2)+'\n')

if __name__ == '__main__':
    if sys.argv[1:] == ['failure']:
        status('Collection or validation failed after three attempts. See Actions run log.')
    else:
        validate()
        status(None)
