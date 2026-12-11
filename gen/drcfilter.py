#!/usr/bin/env python3
"""Run KiCad DRC and list violations that do not involve unplaced footprints (those still at 0,0).

python3 gen/drcfilter.py <board.kicad_pcb> [types,...]
"""
import collections
import json
import re
import subprocess
import sys
import tempfile

import pcbnew

pcb = sys.argv[1]
want = set(sys.argv[2].split(',')) if len(sys.argv) > 2 else None
b = pcbnew.LoadBoard(pcb)
unplaced = {f.GetReference() for f in b.GetFootprints() if f.GetPosition().x == 0 and f.GetPosition().y == 0}
with tempfile.NamedTemporaryFile(suffix='.json') as t:
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--severity-error', '--format', 'json', '-o', t.name, pcb],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    d = json.load(open(t.name))
ref_re = re.compile(r'(?: of |Footprint )([A-Z#]+\d+)')
out = []
for v in d['violations']:
    refs = [m.group(1) for i in v['items'] for m in [ref_re.search(i['description'])] if m]
    if any(r in unplaced for r in refs):
        continue
    if want and v['type'] not in want:
        continue
    out.append(v)
print(collections.Counter(v['type'] for v in out))
for v in out[:60]:
    print(v['type'], '|', ' || '.join('%s @%.2f,%.2f' % (i['description'][:60], i['pos']['x'], i['pos']['y'])
                                     for i in v['items']))
