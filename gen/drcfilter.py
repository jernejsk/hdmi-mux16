#!/usr/bin/env python3
"""Run KiCad DRC and list violations that do not involve unplaced footprints (those still at 0,0).

python3 gen/drcfilter.py <board.kicad_pcb> [types,...]
"""
import collections
import json
import os
import re
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

import pcbnew

pcb = sys.argv[1]
want = set(sys.argv[2].split(',')) if len(sys.argv) > 2 else None
b = pcbnew.LoadBoard(pcb)
unplaced = {f.GetReference() for f in b.GetFootprints() if f.GetPosition().x == 0 and f.GetPosition().y == 0}
with tempfile.NamedTemporaryFile(suffix='.json') as t:
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--schematic-parity', '--severity-error', '--format', 'json', '-o', t.name, pcb],
                   check=True, stdout=subprocess.DEVNULL)
    d = json.load(open(t.name))
# A stricter custom clearance replaces KiCad's default clearance on
# the same pair of items. Masking the custom result can therefore hide
# a real manufacturing error even inside an exempt pin field. Check
# default clearances separately without editing the project.
with tempfile.TemporaryDirectory() as work:
    src = Path(pcb).resolve()
    tmp = Path(work) / src.name
    shutil.copyfile(src, tmp)
    shutil.copyfile(src.with_suffix('.kicad_pro'), tmp.with_suffix('.kicad_pro'))
    report = tmp.with_suffix('.json')
    subprocess.run(['kicad-cli', 'pcb', 'drc', '--severity-error', '--format', 'json',
                    '-o', str(report), str(tmp)], check=True, stdout=subprocess.DEVNULL)
    base = json.loads(report.read_text())
# Keep every base error, plus any distinct project-specific checks.
seen = {json.dumps(v, sort_keys=True) for v in d['violations']}
d['violations'].extend(v for v in base['violations'] if json.dumps(v, sort_keys=True) not in seen)
ref_re = re.compile(r'(?: of |Footprint )([A-Z#]+\d+)')
out = []
for v in d['violations']:
    refs = [m.group(1) for i in v['items'] for m in [ref_re.search(i['description'])] if m]
    if any(r in unplaced for r in refs):
        continue
    if want and v['type'] not in want:
        continue
    out.append(v)
# TMDS spacing rules (hw/*/*.kicad_dru): KiCad cannot express the pin-field exception, so
# gen/tmdscheck.py checks them exactly instead
# Only track and via pairs can use the pin-field exception. Never
# filter a pour violation, including on the bottom crossover layer.
tm = [v for v in out if 'TMDS to' in v['description'] and len(v['items']) == 2 and
      all(i['description'].startswith(('Track ', 'Via ')) for i in v['items'])]
out = [v for v in out if v not in tm]
print(collections.Counter(v['type'] for v in out), 'TMDS rule hits left to tmdscheck:', len(tm),
      'unconnected:', len(d['unconnected_items']))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tmdscheck  # noqa: E402
hits = tmdscheck.check(pcb)
print('tmdscheck: %d items closer to TMDS than allowed outside pin fields' % len(hits))
for h in sorted(hits, key=lambda h: h[4])[:20]:
    print('  %-14s %-5s %s gap %.3f < %.1f @%.2f,%.2f' % (h[0], h[1], 'locked' if h[2] else 'router', h[4], h[3],
                                                        h[5], h[6]))
for v in out[:60]:  # first 60
    print(v['type'], '|', ' || '.join('%s @%.2f,%.2f' % (i['description'][:60], i['pos']['x'], i['pos']['y'])
                                     for i in v['items']))
parity = d['schematic_parity']
for issue in parity[:20]:
    print('schematic parity:', issue['description'])
if unplaced:
    print('unplaced:', sorted(unplaced))
sys.exit(int(bool(out or hits or d['unconnected_items'] or parity or unplaced)))
