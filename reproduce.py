"""Reread the public blockchain for an archived proof, using a fresh cache if requested."""
import argparse
import json
from pathlib import Path
import witness

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    args=parser.parse_args()
    proof=json.loads((args.directory/'proof.json').read_bytes())
    recorded=json.loads((args.directory/'snapshot.json').read_bytes())
    actual=witness.certify(proof['anchor'],proof['pages'],proof['end'],len(recorded['rows']))
    for field in ('block_id','rows','benchmark_rank','witnesses','unseen_upper_bound_raw'):
        if actual[field]!=recorded[field]:raise SystemExit('Mismatch: '+field)
    print('Verified',actual['block_id'],len(actual['rows']),'rows')
