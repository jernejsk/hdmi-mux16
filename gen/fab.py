#!/usr/bin/env python3
"""JLCPCB fabrication outputs: gerbers + drill zip, BOM, CPL, fab notes, schematic PDF, renders,
stock check.

python3 gen/fab.py [--p0] [--boards N] [--no-stock] [--no-docs]     -> fab/main/ or fab/phase0/
"""
import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import pcbnew

GEN = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, GEN)
ROOT = os.path.normpath(os.path.join(GEN, '..'))
BOARDS = {'main': 'hdmi-mux16', 'phase0': 'hdmi-mux16-p0'}
NAME = PCB = SCH = FAB = None


def select(board):
    global NAME, PCB, SCH, FAB
    NAME = BOARDS[board]
    PCB = os.path.join(ROOT, 'hw', board, NAME + '.kicad_pcb')
    SCH = os.path.join(ROOT, 'hw', board, NAME + '.kicad_sch')
    FAB = os.path.join(ROOT, 'fab', board)


# Rotation/offset of each LCSC part onto JLC's own footprint, measured by gen/jlc_rot.py
JLC_ROT = json.load(open(os.path.join(GEN, 'jlc_rot.json')))

NOTES = """# HDMI-MUX16 {title} rev {rev}: fabrication notes

## PCB

- 4 layers, 1.6 mm, FR-4 TG155, {w:.1f} x {h:.1f} mm, single board (no panel unless JLCPCB requires one).
- Stackup **JLC04161H-3313** (L1-L2 and L3-L4 prepreg 3313, 0.1 mm), outer copper 1 oz, inner 0.5 oz.
- **Impedance control: yes.** 100 ohm differential, coated microstrip on L1 over L2 and L4 over L3:
  nominal 0.15 mm trace, 0.35 mm gap (TMDS). Preserve the designed launch and crossover geometry.
- Surface finish ENIG, green solder mask, white silkscreen.
- Vias: 0.3 mm drill / 0.5 mm pad (signal), 0.4 / 0.8 mm (supply). **Vias tented** (silkscreen crosses
  some via pads). The exposed pads of the TS3DV642 and TDP0604 carry plain 0.3 mm thermal vias:
  tented, no via-in-pad filling (the paste windows are kept clear of them).
- Minimum routed trace width / clearance 0.15 / 0.15 mm, minimum drill 0.3 mm, copper to edge >= 0.3 mm except the
  connector shells and mouths, which reach the edge.
- Mounting holes: {holes} x 3.2 mm plated.

## Assembly (PCBA)

- **Standard PCBA** (not Economic): the TDP0604 (WQFN-40, 0.4 mm pitch) is Standard-only. JLCPCB adds
  5 mm edge rails on the short sides for it.
- Top side only. BOM: `bom_jlc.csv`, placement: `cpl_jlc.csv` (rotations matched to JLCPCB's footprints).
{assembly}

## Files

- `{name}-gerbers.zip`: gerbers (F.Cu, In1.Cu, In2.Cu, B.Cu, masks, paste, silkscreen, Edge.Cuts) + Excellon drill.
- `bom_jlc.csv`, `cpl_jlc.csv`, `{name}-schematic.pdf`, `render-top.png`, `render-bottom.png`.
"""


def kicad_rot(p, deg):
    # KiCad orientation: positive = counter-clockwise on screen (y axis down)
    a = math.radians(deg)
    return (p[0] * math.cos(a) + p[1] * math.sin(a), -p[0] * math.sin(a) + p[1] * math.cos(a))


def run(*a):
    subprocess.run(a, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def plot_board(g):
    run('kicad-cli', 'pcb', 'export', 'gerbers', '-o', g + '/', '--layers',
        'F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts',
        '--subtract-soldermask', PCB)
    run('kicad-cli', 'pcb', 'export', 'drill', '-o', g + '/', '--format', 'excellon', '--excellon-units', 'mm',
        '--excellon-separate-th', PCB)


def gerbers():
    g = os.path.join(FAB, 'gerbers')
    shutil.rmtree(g, ignore_errors=True)
    os.makedirs(g)
    plot_board(g)
    z = os.path.join(FAB, NAME + '-gerbers.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(os.listdir(g)):
            zf.write(os.path.join(g, f), f)
    return z


def nat(r):
    return (re.sub(r'\d', '', r), int(re.sub(r'\D', '', r) or 0))


def assembly_data():
    board = pcbnew.LoadBoard(PCB)
    groups, cpl, missing = {}, [], []
    for fp in board.GetFootprints():
        a = fp.GetAttributes()
        if fp.IsDNP() or a & pcbnew.FP_EXCLUDE_FROM_BOM:
            continue
        lcsc = fp.GetFieldText('LCSC') if fp.HasField('LCSC') else ''
        if not lcsc:
            raise SystemExit('no LCSC field on ' + fp.GetReference())
        name = fp.GetFPID().GetLibItemName().wx_str()
        groups.setdefault((lcsc, fp.GetValue(), name), []).append(fp.GetReference())
        if a & pcbnew.FP_EXCLUDE_FROM_POS_FILES:
            continue
        pos, phi = fp.GetPosition(), fp.GetOrientationDegrees()
        j = JLC_ROT.get(lcsc)
        if j is None:
            missing.append(lcsc)
            continue
        tx, ty = kicad_rot(j['offset'], phi)
        x, y = pcbnew.ToMM(pos.x) + tx, pcbnew.ToMM(pos.y) + ty
        cpl.append((fp.GetReference(), x, -y, 'Top' if fp.GetLayer() == pcbnew.F_Cu else 'Bottom',
                    (phi + j['rotation']) % 360))
    if missing:
        raise SystemExit('Missing CPL rotation data for ' + ' '.join(sorted(set(missing))))
    return groups, cpl


def bom_cpl(groups, cpl):
    with open(os.path.join(FAB, 'bom_jlc.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #', 'Qty'])
        for (lcsc, val, name), refs in sorted(groups.items(), key=lambda kv: nat(sorted(kv[1], key=nat)[0])):
            w.writerow([val, ','.join(sorted(refs, key=nat)), name, lcsc, len(refs)])
    with open(os.path.join(FAB, 'cpl_jlc.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
        for r in sorted(cpl, key=lambda r: nat(r[0])):
            w.writerow([r[0], '%.4fmm' % r[1], '%.4fmm' % r[2], r[3], '%g' % r[4]])


def stock_check(groups, boards):
    import jlc
    bad, total = [], 0.0
    for (lcsc, val, name), refs in sorted(groups.items()):
        need = len(refs) * boards
        try:
            hits = [c for c in jlc.search(lcsc, 5) if c.get('componentCode') == lcsc]
        except Exception as e:      # network
            print('%-9s lookup failed: %s' % (lcsc, e))
            continue
        st = hits[0].get('stockCount') if hits else 0
        price, lib = 0.0, '?'
        if hits:
            for pr in hits[0].get('componentPrices') or []:
                if pr['startNumber'] <= need and (pr['endNumber'] == -1 or need <= pr['endNumber']):
                    price = pr['productPrice']
            lib = hits[0].get('componentLibraryType')
        total += price * need
        flag = '' if st and st >= 10 * need else '  <-- LOW STOCK'
        print('%-9s %-6s %-22s need %4d stock %-8s $%.4f%s' % (lcsc, lib, val[:22], need, st, price, flag))
        if flag:
            bad.append(lcsc)
    print('approx. component cost for %d boards: $%.2f' % (boards, total))
    return bad


def size(board):
    if board == 'main':
        from main_pcb import H, W
    else:
        from p0_pcb import H, W
    return W, H


def docs(board):
    run('kicad-cli', 'sch', 'export', 'pdf', '-o', os.path.join(FAB, NAME + '-schematic.pdf'), SCH)
    W, H = size(board)
    w, h = 1800, int(1800 * H / W)
    for side in ('top', 'bottom'):
        subprocess.run(['kicad-cli', 'pcb', 'render', '--side', side, '--width', str(w), '--height', str(h),
                        '--quality', 'high', '-o', os.path.join(FAB, 'render-%s.png' % side), PCB],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


ASSEMBLY = {
    'main': """- Hand-soldered THT: 18 HDMI receptacle shell legs (4 each), barrel jack, USB-C shell pegs.
- DNP (footprints only, not in the BOM): input TMDS ESD, debug/expansion headers J5-J9, EQ straps, DDC/CEC pull-ups.
- Check U30 pin 1 in the preview (C50714, 180° library correction). Fit C200, R85/R86 and 4.7 kΩ R82.
- Confirm U16 availability before ordering. Check R88, R89, R94 and R95 are all 82 kΩ (C4142).
  Verify the symmetric 0402 placement in the assembler preview.
- Keep the 0.125 mm inner GND webs and 0.155 mm plane clearances. Review antipads before CAM edits.
- Fit R139–R141. Follow [the pilot procedure](../../docs/main-bringup.md) before connecting multiple DUTs.""",
    'phase0': """- **Archived. Do not fabricate. The redriver channel mapping is incorrect.**\n- Hand-soldered THT: 4 HDMI receptacle shell legs (4 each), barrel jack.
- DNP (footprints only, not in the BOM): input TMDS ESD, CTRL header (2.54 mm 2x12), DDC/CEC pull-ups,
  TDP0604 strap resistors, the alternative select straps.
- TDP0604 stock at LCSC is low: buy ahead and consign if JLCPCB has none.""",
}


def notes(board):
    from main_finish import REV
    W, H = size(board)
    title = 'main board' if board == 'main' else 'Phase 0 test board'
    holes = sum(1 for fp in pcbnew.LoadBoard(PCB).GetFootprints() if str(fp.GetReference()).startswith('H'))
    with open(os.path.join(FAB, 'fab-notes.md'), 'w') as f:
        f.write(NOTES.format(title=title, rev=REV if board == 'main' else 'A', w=W, h=H, name=NAME, holes=holes, assembly=ASSEMBLY[board]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--p0', action='store_true', help='Phase 0 test board')
    ap.add_argument('--boards', type=int, default=2)
    ap.add_argument('--no-stock', action='store_true')
    ap.add_argument('--no-docs', action='store_true')
    a = ap.parse_args()
    board = 'phase0' if a.p0 else 'main'
    select(board)
    os.makedirs(FAB, exist_ok=True)
    if board == 'main':
        # Do not replace release files with an incomplete routing checkpoint.
        with tempfile.TemporaryDirectory() as work:
            run('kicad-cli', 'sch', 'erc', '--severity-error', '--exit-code-violations',
                '-o', os.path.join(work, 'erc.rpt'), SCH)
        subprocess.run([sys.executable, os.path.join(GEN, 'drcfilter.py'), PCB], check=True)
    groups, cpl = assembly_data()
    z = gerbers()
    bom_cpl(groups, cpl)
    notes(board)
    print('gerbers:', z)
    print('BOM lines:', len(groups), ' placements:', sum(len(v) for v in groups.values()))
    if not a.no_docs:
        docs(board)
    if not a.no_stock:
        bad = stock_check(groups, a.boards)
        if bad:
            print('stock problems: ' + ' '.join(bad))


if __name__ == '__main__':
    main()
