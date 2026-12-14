#!/usr/bin/env python3
"""HDMI-MUX16 Phase 0 test board schematic.

Run: python3 gen/p0_sch.py   (writes hw/phase0/*.kicad_sch)
The worst-case path of the main board, cut out with its real geometry: IN2/IN3 (J102/J103) -> M1L1 ->
M2L0 -> M3L -> L4 -> TDP0604 -> demux -> OUT-A/OUT-B. Net and part names follow the main board, so
the main board's TMDS routing code lays out the same copper. Unselected ports: M1L1 has the real
neighbour input, M2L0 and L4 see the real bundles from dummy muxes M1L0 and M3R, M3L port A is open
(its branch lies outside the cut-out). Control by DIP switch or the CTRL header; no MCU.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main_sch as M  # noqa: E402
from blocks import Ctx  # noqa: E402
from project import write_project  # noqa: E402
from schgen import Design  # noqa: E402

HW = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hw', 'phase0')
NAME = 'hdmi-mux16-p0'

d = Design(NAME, rev='A', company='HDMI-MUX16')
c = Ctx(d)
M.d, M.c = d, c

# TDP0604 pin-strap pins: DNP 1k footprints to +3V3 and to GND on each (fit 1k / 20k as the
# datasheet level table needs; both open = floating level)
STRAPS = (('17', 'RD_MODE'), ('35', 'RD_EQ0'), ('8', 'RD_EQ1'), ('38', 'RD_TXSWG'), ('29', 'RD_TXPRE'))

# DIP switch: every switch OFF = the main board's no-firmware state; ON = the other level.
# (net, default pull, switch label)
DIP = (('MUX_EN', 'GND', 'TREE ON'), ('TDP_EN', 'GND', 'TDP ON'), ('HPD_KILL', '+3V3', 'HPD ON'),
       ('SEL_L0', '+3V3', 'IN3'), ('SEL_OUT', 'GND', 'OUT-B'), ('DMX_EN', '+3V3', 'DMX OFF'),
       ('OUT5V_EN_A', '+3V3', '5V A OFF'), ('OUT5V_EN_B', '+3V3', '5V B OFF'))

CTRL = ('MUX_EN', 'TDP_EN', 'HPD_KILL', 'SEL_L0', 'SEL_L1', 'SEL_L2', 'SEL_F', 'SEL_OUT', 'DMX_EN',
        'OUT5V_EN_A', 'OUT5V_EN_B', 'OUT5V_FLT_A', 'OUT5V_FLT_B', 'OUT_HPD_A', 'OUT_HPD_B', 'IN2_5VS',
        'IN3_5VS', 'I2C1_SCL', 'I2C1_SDA', '+3V3')


def input_sheet():
    s = d.sheet('Inputs', 'in.kicad_sch', 'IN2 / IN3 (main board J102 / J103), +5 V sense', paper='A3')
    s.text('Same parts and layout as the main board inputs. +5 V sense divider to the CTRL header only. '
           'TMDS ESD DNP.', (25.4, 20.32))
    for i, n in enumerate((2, 3)):
        x = 45.72 + i * 101.6
        c.hdmi(s, (x, 71.12), 'IN%d' % n, 'IN%d_5V' % n, ref='J%d' % (100 + n), label='IN %d' % n)
        c.flag(s, (x - 25.4, 27.94), 'IN%d_5V' % n)
        c.srv05(s, (x, 152.4), 'IN%d' % n, 'IN%d_5V' % n)
        c.tpd4e(s, (x + 40.64, 152.4), 'IN%d' % n, ('D2', 'D1'), dnp=True)
        c.tpd4e(s, (x + 40.64, 180.34), 'IN%d' % n, ('D0', 'CK'), dnp=True)
    t = c.table(s, 30.48, 215.9, rows=4, colw=48.26)
    for n in (2, 3):
        t.add('R0402', '100k', 'IN%d_HPD' % n, 'GND')
        t.add('R0402', '100k', 'IN%d_5V' % n, 'IN%d_5VS' % n)
        t.add('R0402', '150k', 'IN%d_5VS' % n, 'GND')
        t.add('C0402', '10n', 'IN%d_5VS' % n, 'GND')


def tree_sheet():
    s = d.sheet('Tree', 'tree.kicad_sch', 'M1L1 -> M2L0 -> M3L, dummy M1L0 / M3R', paper='A3')
    s.text('Path IN2/IN3 -> M1L1 -> M2L0 port A (SEL_L1 low) -> M3L port B (SEL_L2 high) -> L4 port B '
           '(SEL_F high). M1L0 and M3R are populated dummies with open ports: they terminate the real '
           'unselected bundles into M2L0 port B and L4 port A. M3L port A is open.', (25.4, 20.32))
    c.ts3dv642(s, (71.12, 96.52), 'M1L0', None, None, 'MUX_EN', 'SEL_L0')
    c.ts3dv642(s, (203.2, 96.52), 'M1L1', 'IN3', 'IN2', 'MUX_EN', 'SEL_L0')
    c.ts3dv642(s, (71.12, 210.82), 'M2L0', 'M1L1', 'M1L0', 'MUX_EN', 'SEL_L1')
    c.ts3dv642(s, (203.2, 210.82), 'M3L', None, 'M2L0', 'MUX_EN', 'SEL_L2')
    c.ts3dv642(s, (335.28, 96.52), 'M3R', None, None, 'MUX_EN', 'GND')
    t = c.table(s, 304.8, 182.88, rows=6, colw=50.8)
    for k in range(5):
        t.add('C0402', '100n', '+3V3', 'GND')
    for k in range(2):
        t.add('C0402', '1u', '+3V3', 'GND')


def control_sheet():
    s = d.sheet('Control', 'ctrl.kicad_sch', 'DIP switch, select straps, CTRL / I2C headers, probe points',
                paper='A3')
    s.text('All DIP switches OFF = main board safe-off defaults (tree off, redriver off, HPD killed, IN2, '
           'OUT-A). For an external controller on CTRL leave every switch OFF. Select straps fit the path '
           'IN3/IN2 -> M2L0 A -> M3L B -> L4 B.', (25.4, 20.32))
    pins = {}
    for k, (net, pull, _) in enumerate(DIP):
        other = '+3V3' if pull == 'GND' else 'GND'
        pins[str(k + 1)] = net
        pins[str(16 - k)] = other
    c.part(s, 'DIP8', 'CTRL', (71.12, 81.28), pins,
           fields={'Function': ', '.join('%d %s' % (k + 1, lbl) for k, (_, _, lbl) in enumerate(DIP))})
    t = c.table(s, 139.7, 45.72, rows=12, colw=55.88)
    for net, pull, _ in DIP:
        t.add('R0402', '10k', pull, net) if pull == '+3V3' else t.add('R0402', '1k' if net == 'MUX_EN' else '10k', net, pull)
    # path select straps: fitted value sets the path, the DNP one is the alternative
    for net, up in (('SEL_L1', False), ('SEL_L2', True), ('SEL_F', True)):
        t.add('R0402', '10k', '+3V3', net, dnp=not up)
        t.add('R0402', '10k', net, 'GND', dnp=up)
    t.add('R0402', '10k', '+3V3', 'OUT5V_FLT_A')
    t.add('R0402', '10k', '+3V3', 'OUT5V_FLT_B')
    t.add('R0402', '4k7', '+3V3', 'I2C1_SCL')
    t.add('R0402', '4k7', '+3V3', 'I2C1_SDA')
    hp = {}
    for k, net in enumerate(CTRL):
        hp[str(k + 1)] = net
    for k in range(len(CTRL), 24):
        hp[str(k + 1)] = 'GND'
    c.part(s, 'HDR2x12', 'CTRL', (71.12, 165.1), hp, dnp=True,
           fields={'Function': 'external controller'})
    c.part(s, 'JSTSH4', 'I2C', (139.7, 165.1), {'1': 'GND', '2': '+3V3', '3': 'I2C1_SDA', '4': 'I2C1_SCL'},
           fields={'Function': 'Qwiic / STEMMA QT pinout'})
    probes = ('IN2_SCL', 'IN2_SDA', 'IN3_SCL', 'IN3_SDA', 'IN3_HPD', 'OUTA_SCL', 'OUTA_SDA', 'OUTA_HPD',
              'OUTB_SCL', 'OUTB_SDA', 'OUTB_HPD', 'RD_HPDIN', 'MUX_HPD', 'GND', 'GND', 'GND', 'GND')
    for k, net in enumerate(probes):
        c.part(s, 'TP', 'TP', (215.9 + (k % 7) * 20.32, 152.4 + (k // 7) * 20.32), {'1': net},
               hide_value=True)


def build():
    M.power_sheet(holes=4, fids=3)
    input_sheet()
    tree_sheet()
    M.core_sheet(straps=STRAPS)
    M.output_sheet()
    control_sheet()


if __name__ == '__main__':
    build()
    os.makedirs(HW, exist_ok=True)
    g = d.write(HW, 'HDMI-MUX16 Phase 0 test board')
    write_project(HW, NAME)
    print('sheets:', len(d.sheets), 'global nets:', len(g))
