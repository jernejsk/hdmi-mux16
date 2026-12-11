#!/usr/bin/env python3
"""Project symbol library hw/lib/hdmi-mux16.kicad_sym.

Box symbols are generated from the pin tables below (taken from the datasheets in
docs/design-note.md); STM32G071CBTx is the KiCad STM32G081CBTx symbol renamed
(same LQFP-48 pinout, G081 = G071 + AES).
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import Sym as S, dump, find, find1, parse  # noqa: E402

LIB = 'hdmi-mux16'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hw', 'lib', LIB + '.kicad_sym')
G = 2.54


def _font():
    return [S('effects'), [S('font'), [S('size'), 1.27, 1.27]]]


def _prop(k, v, x, y, hide=False, just=None):
    eff = _font()
    if just:
        eff.append([S('justify'), S(just)])
    if hide:
        eff.append([S('hide'), S('yes')])
    return [S('property'), k, v, [S('at'), x, y, 0], eff]


def box(name, ref, left, right, top=(), bottom=(), width=None, fp='', ds='', desc='', value=None):
    """left/right/top/bottom: lists of (num, name, type) or None (gap).
    Pins on the left point right, etc.  Lib coordinates (y up)."""
    nl, nr = len(left), len(right)
    rows = max(nl, nr)
    h = (rows + 1) * G
    if width is None:
        lw = max([len(p[1]) for p in left if p] + [1])
        rw = max([len(p[1]) for p in right if p] + [1])
        width = max(G * 4, round((lw + rw) * 1.27 / G + 2) * G)
        width = max(width, (max(len(top), len(bottom)) + 1) * G)
    x0, x1 = -width / 2, width / 2
    y0, y1 = h / 2, -h / 2
    x0 = round(x0 / G) * G
    x1 = x0 + round(width / G) * G
    y0 = round(y0 / G) * G
    y1 = y0 - (rows + 1) * G
    pins = []

    def pin(p, x, y, rot):
        num, pname, typ = p
        hide = typ.endswith('!')
        typ = typ.rstrip('!')
        node = [S('pin'), S(typ), S('line'), [S('at'), x, y, rot], [S('length'), G]]
        if hide:
            node.append([S('hide'), S('yes')])
        node += [[S('name'), pname, _font()], [S('number'), str(num), _font()]]
        pins.append(node)

    for i, p in enumerate(left):
        if p:
            pin(p, x0 - G, y0 - (i + 1) * G, 0)
    for i, p in enumerate(right):
        if p:
            pin(p, x1 + G, y0 - (i + 1) * G, 180)
    for i, p in enumerate(top):
        if p:
            pin(p, x0 + (i + 1) * G, y0 + G, 270)
    for i, p in enumerate(bottom):
        if p:
            pin(p, x0 + (i + 1) * G, y1 - G, 90)
    sym = [S('symbol'), name, [S('pin_names'), [S('offset'), 1.016]], [S('exclude_from_sim'), S('no')],
           [S('in_bom'), S('yes')], [S('on_board'), S('yes')],
           _prop('Reference', ref, x0, y0 + 1.27, just='left'),
           _prop('Value', value or name, x0, y1 - 1.27, just='left'),
           _prop('Footprint', fp, 0, 0, hide=True),
           _prop('Datasheet', ds, 0, 0, hide=True),
           _prop('Description', desc, 0, 0, hide=True),
           [S('symbol'), name + '_0_1',
            [S('rectangle'), [S('start'), x0, y0], [S('end'), x1, y1],
             [S('stroke'), [S('width'), 0.254], [S('type'), S('default')]],
             [S('fill'), [S('type'), S('background')]]]],
           [S('symbol'), name + '_1_1'] + pins,
           [S('embedded_fonts'), S('no')]]
    return sym


P, I, O, B, W, N = 'passive', 'input', 'output', 'bidirectional', 'power_in', 'no_connect'

# --------------------------------------------------------------------------- TS3DV642 (SCDS343F)
TS3DV642 = box(
    'TS3DV642', 'U',
    left=[(1, 'VCC', W), (2, 'EN', I), (16, 'SEL1', I), (17, 'SEL2', I), None,
          (5, 'D0+', P), (6, 'D0-', P), (7, 'D1+', P), (8, 'D1-', P), (10, 'D2+', P), (11, 'D2-', P),
          (12, 'D3+', P), (13, 'D3-', P), None, (3, 'SCL', P), (4, 'SDA', P), (14, 'HPD', P), (15, 'CEC', P),
          None, (9, 'NC', N), (30, 'NC', N), (43, 'GND', W)],
    right=[(38, 'D0+A', P), (37, 'D0-A', P), (36, 'D1+A', P), (35, 'D1-A', P), (34, 'D2+A', P), (33, 'D2-A', P),
           (32, 'D3+A', P), (31, 'D3-A', P), (42, 'SCL_A', P), (41, 'SDA_A', P), (19, 'HPD_A', P), (18, 'CEC_A', P),
           None,
           (29, 'D0+B', P), (28, 'D0-B', P), (27, 'D1+B', P), (26, 'D1-B', P), (25, 'D2+B', P), (24, 'D2-B', P),
           (23, 'D3+B', P), (22, 'D3-B', P), (40, 'SCL_B', P), (39, 'SDA_B', P), (21, 'HPD_B', P), (20, 'CEC_B', P)],
    fp='Package_DFN_QFN:WQFN-42-1EP_3.5x9mm_P0.5mm_EP2.05x7.55mm',
    ds='https://www.ti.com/lit/ds/symlink/ts3dv642.pdf',
    desc='12-channel 2:1 mux/demux, HDMI 2.0 6 Gbps, EN=H on, SEL1=H: SEL2 L=A H=B', width=20.32)

# --------------------------------------------------------------------------- TDP0604 (SLLSFJ8A)
TDP0604 = box(
    'TDP0604', 'U',
    left=[(9, 'IN_D2p', I), (10, 'IN_D2n', I), (12, 'IN_D1p', I), (13, 'IN_D1n', I), (15, 'IN_D0p', I),
          (16, 'IN_D0n', I), (18, 'IN_CLKp', I), (19, 'IN_CLKn', I), None,
          (11, 'HPD_OUT', O), (24, 'LV_DDC_SCL', B), (25, 'LV_DDC_SDA', B), None,
          (21, 'SCL/CFG0', B), (22, 'SDA/CFG1', B), (7, 'EN', I), (17, 'MODE', I), (35, 'ADDR/EQ0', I),
          (8, 'EQ1', I), (4, 'CTLEMAP_SEL', I), (5, 'LINEAR_EN', I), (2, 'HPDOUT_SEL', I), (23, 'AC_EN', I)],
    right=[(40, 'OUT_D2p', O), (39, 'OUT_D2n', O), (37, 'OUT_D1p', O), (36, 'OUT_D1n', O), (34, 'OUT_D0p', O),
           (33, 'OUT_D0n', O), (31, 'OUT_CLKp', O), (30, 'OUT_CLKn', O), None,
           (32, 'HPD_IN', I), (27, 'HV_DDC_SCL', B), (26, 'HV_DDC_SDA', B), None,
           (38, 'TXSWG', I), (29, 'TXPRE', I), (3, 'TEST1', O), None,
           (1, 'VCC', W), (6, 'VCC', P + '!'), (20, 'VCC', P + '!'), (28, 'VCC', P + '!'), (14, 'VIO', W),
           (41, 'GND', W)],
    fp='Package_DFN_QFN:Texas_RNQ0040A_WQFN-40-1EP_6x4mm_P0.4mm_EP4.7x2.7mm',
    ds='https://www.ti.com/lit/ds/symlink/tdp0604.pdf',
    desc='HDMI 2.0 6 Gbps hybrid (linear/limited) redriver', width=25.4)

# --------------------------------------------------------------------------- TPS2553DBV
TPS2553 = box(
    'TPS2553DBV', 'U',
    left=[(1, 'IN', W), (3, 'EN', I), (5, 'ILIM', P)],
    right=[(6, 'OUT', 'power_out'), (4, '~{FAULT}', 'open_collector'), (2, 'GND', W)],
    fp='Package_TO_SOT_SMD:SOT-23-6', ds='https://www.ti.com/lit/ds/symlink/tps2553.pdf',
    desc='Adjustable current-limited power switch, EN active high, reverse-voltage protection',
    width=12.7)

# --------------------------------------------------------------------------- LDL1117S33R (SOT-223, tab = VOUT)
LDL1117 = box(
    'LDL1117S33R', 'U',
    left=[(3, 'VIN', W)], right=[(2, 'VOUT', 'power_out')], bottom=[None, (1, 'GND', W)],
    fp='Package_TO_SOT_SMD:SOT-223-3_TabPin2', ds='https://www.st.com/resource/en/datasheet/ldl1117.pdf',
    desc='1.2 A LDO, 3.3 V, 18 V max input, 350 mV dropout', width=10.16)

# --------------------------------------------------------------------------- SRV05-4 (SOT-23-6)
SRV05 = box(
    'SRV05-4', 'D',
    left=[(1, 'IO1', P), (3, 'IO2', P), (4, 'IO3', P), (6, 'IO4', P)],
    right=[(5, 'VP', P), None, (2, 'GND', P)],
    fp='Package_TO_SOT_SMD:SOT-23-6', ds='https://www.semtech.com/products/circuit-protection/low-capacitance/srv05-4',
    desc='4-line low-capacitance TVS array with rail clamp', width=10.16)

# --------------------------------------------------------------------------- TPD4E05U06DQA, flow-through
# NC pads 10/9/7/6 sit opposite 1/2/4/5 and carry the same net for straight-through routing.
TPD4E = box(
    'TPD4E05U06_FT', 'D',
    left=[(1, 'D1+', P), (2, 'D1-', P), (4, 'D2+', P), (5, 'D2-', P)],
    right=[(10, 'D1+', P), (9, 'D1-', P), (7, 'D2+', P), (6, 'D2-', P)],
    bottom=[None, (3, 'GND', W), (8, 'GND', P + '!')],
    fp='Package_SON:USON-10_2.5x1.0mm_P0.5mm', ds='https://www.ti.com/lit/ds/symlink/tpd4e05u06.pdf',
    desc='4-ch 0.5 pF ESD array, flow-through (NC pads carry the line)', width=10.16)


def stm32g071():
    lib = parse(open('/usr/share/kicad/symbols/MCU_ST_STM32G0.kicad_sym').read())
    syms = {s[1]: s for s in find(lib, 'symbol')}
    s = copy.deepcopy(syms['STM32G081CBTx'])
    assert not find1(s, 'extends')
    old = s[1]
    s[1] = 'STM32G071CBTx'
    for sub in find(s, 'symbol'):
        sub[1] = sub[1].replace(old, 'STM32G071CBTx')
    for p in find(s, 'property'):
        if p[1] == 'Value':
            p[2] = 'STM32G071CBTx'
        if p[1] == 'Datasheet':
            p[2] = 'https://www.st.com/resource/en/datasheet/stm32g071cb.pdf'
        if p[1] == 'Description':
            p[2] = 'STM32G071CBT6, Cortex-M0+ 64 MHz, 128 KB flash, 36 KB RAM, LQFP-48'
    return s


def main():
    syms = [TS3DV642, TDP0604, TPS2553, LDL1117, SRV05, TPD4E, stm32g071()]
    out = [S('kicad_symbol_lib'), [S('version'), 20241209], [S('generator'), 'hdmi_mux16_symlib'],
           [S('generator_version'), '9.0']] + syms
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w') as f:
        f.write(dump(out) + '\n')
    print('wrote', os.path.normpath(OUT), len(syms), 'symbols')


if __name__ == '__main__':
    main()
