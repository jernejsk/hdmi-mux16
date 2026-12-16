"""Audit the main pilot export against the routed KiCad board and the drill/plot folder."""
from pathlib import Path
import csv
import cmath
import json
import math
import re
import tempfile

import fab
import zipfile

import pcbnew

root = Path(__file__).resolve().parents[1]
folder = root / 'fab/main'
board = pcbnew.LoadBoard(str(root / 'hw/main/hdmi-mux16.kicad_pcb'))


def check(ok, why):
    if not ok:
        raise SystemExit(why)


def read(name):
    with (folder / name).open(newline='') as f:
        return list(csv.reader(f))[1:]


bom = {}
for value, refs, footprint, lcsc, qty in read('bom_jlc.csv'):
    check(len(refs.split(',')) == int(qty), 'Unexpected quantity for ' + lcsc)
    for r in refs.split(','):
        check(r not in bom, 'Duplicate BOM ref ' + r)
        bom[r] = value, lcsc, footprint
placements = read('cpl_jlc.csv')
cpl = {row[0] for row in placements}
check(len(cpl) == len(placements), 'Duplicate placement')
corrections = json.loads((root / 'gen/jlc_rot.json').read_text())
positions = {ref: (x, y, side, rot) for ref, x, y, side, rot in placements}
expected = {}
for fp in board.GetFootprints():
    if fp.IsDNP() or fp.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_BOM:
        continue
    r = fp.GetReference()
    expected[r] = fp.GetValue(), fp.GetFieldText('LCSC'), fp.GetFPID().GetLibItemName().wx_str()
    check(r in positions, 'Missing placement ' + r)
    x, y, side, rot = positions[r]
    check(side == 'Top' and fp.GetLayer() == pcbnew.F_Cu, 'Unexpected assembly side ' + r)
    correction = corrections[expected[r][1]]
    angle = fp.GetOrientationDegrees()
    origin = complex(pcbnew.ToMM(fp.GetPosition().x), -pcbnew.ToMM(fp.GetPosition().y))
    dx, dy = correction['offset']
    center = origin + complex(dx, -dy) * cmath.exp(1j * math.radians(angle))
    actual = complex(float(x.removesuffix('mm')), float(y.removesuffix('mm')))
    check(abs(actual - center) < .0001, 'Wrong placement center ' + r)
    check(abs(math.remainder(float(rot) - angle - correction['rotation'], 360)) < .001,
          'Wrong placement rotation ' + r)
check(bom == expected, 'BOM differs from PCB')
check(set(bom) == cpl, 'BOM differs from CPL')
check(bom['R82'][:2] == ('4k7', 'C25900'), 'Wrong HPD series resistor')
check(bom['U30'][:2] == ('SN74LVC2G17', 'C50714'), 'Wrong snoop buffer')
check(bom['C200'][0] == '100n', 'Missing snoop bypass')
for r in ('R85', 'R86'):
    check(bom[r][:2] == ('220k', 'C25767'), 'Wrong snoop bias ' + r)
for r in ('R139', 'R140', 'R141'):
    check(bom[r][:2] == ('0R', 'C17168'), 'Missing production link ' + r)
for r in ('R88', 'R94'):
    check(bom[r][:2] == ('82k', 'C4142'), 'Wrong HPD upper resistor ' + r)
for r in ('R89', 'R95'):
    check(bom[r][:2] == ('82k', 'C4142'), 'Wrong HPD lower resistor ' + r)
check(cpl.isdisjoint({'J9', 'R142', 'R143', 'R144', 'R145'}), 'Optional bench parts populated')
plots = {p.name: p.read_bytes() for p in (folder / 'gerbers').iterdir() if p.is_file()}
for ext in ('gtl', 'gbl', 'g1', 'g2', 'gts', 'gbs', 'gtp', 'gbp', 'gto', 'gbo', 'gm1'):
    check(any(n.endswith('.' + ext) for n in plots), 'Missing plot ' + ext)
for suffix in ('-PTH.drl', '-NPTH.drl'):
    check(any(n.endswith(suffix) for n in plots), 'Missing drill file ' + suffix)
with zipfile.ZipFile(folder / 'hdmi-mux16-gerbers.zip') as archive:
    check({n: archive.read(n) for n in archive.namelist()} == plots, 'Zip and plots differ')
# Plot the committed PCB in a separate directory. Only creation timestamps
# may differ. This also checks the drill coordinates, masks and job metadata.
def normalized(data):
    return re.sub(rb'(?m)^(?:%TF.CreationDate,|G04 Created by KiCad |; DRILL file KiCad |'
                  rb'; #@! TF.CreationDate,|    "CreationDate": )[^\n]*$', b'', data)


fab.select('main')
with tempfile.TemporaryDirectory() as work:
    fab.plot_board(work)
    generated = {p.name: p for p in Path(work).iterdir()}
    check(generated.keys() == plots.keys(), 'Fresh plot file list differs')
    for name, path in generated.items():
        check(normalized(path.read_bytes()) == normalized(plots[name]), 'Stale or changed plot ' + name)
print(f'{len(bom)} assembled parts, {len(cpl)} placements, {len(plots)} matching fabrication files')
