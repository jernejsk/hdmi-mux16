#!/usr/bin/env python3
"""HDMI-MUX16 main board schematic.

Run: python3 gen/main_sch.py   (writes hw/main/*.kicad_sch)
Net naming: IN<n>_<sig> input ports, M<level><L|R><k>_<sig> tree nodes, MUX_* L4 common port,
RD_* redriver output, OUTA_* / OUTB_* output ports. +5V is the 5V_SYS rail after the
reverse-polarity FET.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blocks import Ctx  # noqa: E402
from project import write_project  # noqa: E402
from schgen import Design  # noqa: E402

HW = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hw', 'main')

d = Design('hdmi-mux16', rev='B', company='HDMI-MUX16')
c = Ctx(d)


def leds_595(s, t, ref_at, ser, qh, ins):
    """One 74HC595 driving green 'selected' + yellow '+5 V present' LEDs (low = on) of 4 inputs."""
    q = ['15', '1', '2', '3', '4', '5', '6', '7']
    pins = {'14': ser, '9': qh, '11': 'LED_SCK', '12': 'LED_LATCH', '13': 'LED_OE', '10': '+3V3',
            '16': '+3V3', '8': 'GND'}
    for i, n in enumerate(ins):
        pins[q[2 * i]] = 'IN%d_LEDG' % n
        pins[q[2 * i + 1]] = 'IN%d_LEDY' % n
    c.part(s, '74HC595', '74HC595', ref_at, pins)
    for n in ins:
        t.add('LED0805', 'green', '+3V3', 'IN%d_LEDG_K' % n)
        t.add('R0402', '150R', 'IN%d_LEDG_K' % n, 'IN%d_LEDG' % n)
        t.add('LED0805', 'yellow', '+3V3', 'IN%d_LEDY_K' % n)
        t.add('R0402', '470R', 'IN%d_LEDY_K' % n, 'IN%d_LEDY' % n)
    t.add('C0402', '100n', '+3V3', 'GND')


def input_sheet(side):
    ins = list(range(8)) if side == 'L' else list(range(8, 16))
    s = d.sheet('Inputs %s' % ('left' if side == 'L' else 'right'), 'in_%s.kicad_sch' % side.lower(),
                'Inputs IN%d-IN%d, +5 V sense, LEDs' % (ins[0], ins[-1]), paper='A2')
    s.text('IN%d (top) .. IN%d (bottom) on the %s edge. Input +5 V is sense only (R7): '
           '100k/150k divider, never tied to a rail. No DDC pull-ups. TMDS ESD DNP (loss budget).'
           % (ins[0], ins[-1], 'left' if side == 'L' else 'right'), (25.4, 20.32))
    for i, n in enumerate(ins):
        x = 45.72 + (i % 4) * 71.12
        y = 71.12 + (i // 4) * 96.52
        c.hdmi(s, (x, y), 'IN%d' % n, 'IN%d_5V' % n, ref='J%d' % (100 + n), label='IN %d' % n)
        c.flag(s, (x - 25.4, y - 43.18), 'IN%d_5V' % n)
    for i, n in enumerate(ins):
        c.srv05(s, (40.64 + i * 48.26, 254.0), 'IN%d' % n, 'IN%d_5V' % n)
        c.tpd4e(s, (40.64 + i * 48.26, 281.94), 'IN%d' % n, ('D2', 'D1'), dnp=True)
        c.tpd4e(s, (40.64 + i * 48.26, 309.88), 'IN%d' % n, ('D0', 'CK'), dnp=True)
    t = c.table(s, 30.48, 340.36, rows=4, colw=48.26)
    for n in ins:
        t.add('R0402', '100k', 'IN%d_HPD' % n, 'GND')
        t.add('R0402', '100k', 'IN%d_5V' % n, 'IN%d_5VS' % n)
        t.add('R0402', '150k', 'IN%d_5VS' % n, 'GND')
        t.add('C0402', '10n', 'IN%d_5VS' % n, 'GND')
    # +5 V sense expander (TCA9535: no internal pull-ups, so the dividers set the idle level)
    exp = 'EXP_%s' % side
    pins = {'1': 'EXP_INT_%s' % side, '21': 'GND' if side == 'L' else '+3V3', '2': 'GND', '3': 'GND',
            '22': 'I2C1_SCL', '23': 'I2C1_SDA', '24': '+3V3', '12': 'GND'}
    for k, n in enumerate(ins):
        pins[str(4 + k)] = 'IN%d_5VS' % n
        pins[str(13 + k)] = '%s_P1%d' % (exp, k)
    c.part(s, 'TCA9535', 'TCA9535PWR', (330.2, 71.12), pins,
           fields={'I2C': '0x20' if side == 'L' else '0x21'})
    hp = {str(k + 1): '%s_P1%d' % (exp, k) for k in range(8)}
    hp.update({'9': '+3V3', '10': 'GND'})
    c.part(s, 'HDR2x5', 'EXP', (403.86, 71.12), hp, dnp=True)
    # LED shift registers: chain MCU -> left upper -> left lower -> right upper -> right lower
    chain = {'L': ('LED_DAT', 'LED_C1', 'LED_C2'), 'R': ('LED_C2', 'LED_C3', None)}[side]
    t2 = c.table(s, 454.66, 35.56, rows=17, colw=55.88)
    leds_595(s, t2, (330.2, 149.86), chain[0], chain[1], ins[:4])
    leds_595(s, t2, (330.2, 205.74), chain[1], chain[2], ins[4:])
    t.add('C0402', '100n', '+3V3', 'GND')


def tree_sheet(side):
    s = d.sheet('Tree %s' % ('left' if side == 'L' else 'right'), 'tree_%s.kicad_sch' % side.lower(),
                '8:1 mux tree, %s half' % ('left' if side == 'L' else 'right'), paper='A2')
    ins = list(range(8)) if side == 'L' else list(range(8, 16))
    sel = ['SEL_%s%d' % (side, b) for b in range(3)]
    if side == 'L':
        s.text('Left half: upper input -> port B (SEL high). Logical n = 4*b2 + 2*b1 + b0 (0 = top): '
               'SEL_L0..2 = NOT b0..b2.', (25.4, 20.32))
    else:
        s.text('Right half (180 deg copy): upper input -> port A (SEL low). n = 8 + m, m = 4*b2 + 2*b1 + b0 '
               '(0 = top): SEL_R0..2 = b0..b2.', (25.4, 20.32))

    def upper_lower(up, lo):
        return (lo, up) if side == 'L' else (up, lo)       # returns (A, B)

    for k in range(4):
        a, b = upper_lower('IN%d' % ins[2 * k], 'IN%d' % ins[2 * k + 1])
        c.ts3dv642(s, (71.12 + k * 132.08, 96.52), 'M1%s%d' % (side, k), a, b, 'MUX_EN', sel[0])
    for j in range(2):
        a, b = upper_lower('M1%s%d' % (side, 2 * j), 'M1%s%d' % (side, 2 * j + 1))
        c.ts3dv642(s, (137.16 + j * 264.16, 228.6), 'M2%s%d' % (side, j), a, b, 'MUX_EN', sel[1])
    a, b = upper_lower('M2%s0' % side, 'M2%s1' % side)
    c.ts3dv642(s, (269.24, 228.6), 'M3%s' % side, a, b, 'MUX_EN', sel[2])
    t = c.table(s, 40.64, 314.96, rows=6, colw=50.8)
    for k in range(7):
        t.add('C0402', '100n', '+3V3', 'GND')
    for k in range(4):
        t.add('C0402', '1u', '+3V3', 'GND')


def core_sheet(straps=(), diagnostic=False):
    rail = 'RD_VCC' if diagnostic else '+3V3'
    if diagnostic:
        straps = (('35', 'RD_EQ0'), ('8', 'RD_EQ1'))
    s = d.sheet('Core', 'core.kicad_sch', 'L4 final mux, TDP0604 redriver, output demux, HPD kill', paper='A2')
    s.text('L4: port B = left half (SEL_F high), port A = right half. TDP0604 in I2C mode (MODE floating, '
           '7-bit address 0x5C). Keep LANE_SWAP clear (0x0A bit 7). The crossover between L4 and U16 '
           'preserves physical lane and polarity. Configure linear mode and EQ over I2C.', (25.4, 20.32))
    c.ts3dv642(s, (71.12, 106.68), 'MUX', 'M3R', 'M3L', 'MUX_EN', 'SEL_F')
    c.tdp0604(s, (215.9, 106.68), 'MUX', 'RD', 'TDP_EN', 'RD_HPDIN', 'MUX_HPD', 'I2C1_SCL', 'I2C1_SDA',
              'RD_LVSCL', 'RD_LVSDA', supply=rail, straps=dict({'17': 'RD_MODE'}, **{p: n for p, n in straps}))
    c.ts3dv642(s, (360.68, 106.68), 'RD', 'OUTA', 'OUTB', 'DMX_EN', 'SEL_OUT',
               sb={'com': {'SCL': 'MUX_SCL', 'SDA': 'MUX_SDA', 'CEC': 'MUX_CEC', 'HPD': 'DMX_HPD'}})
    # HPD kill: one FET holds HPD_IN low -> HPD low to every DUT + TDP0604 power-down (terminations off)
    c.part(s, 'NFET', '2N7002', (91.44, 190.5), {'1': 'HPD_KILL', '2': 'GND', '3': 'RD_HPDIN'},
           fields={'Function': 'HPD kill'})
    if diagnostic:
        # Parallel, receive-only translation. Leave the bidirectional 5 V path intact.
        for unit, x, pins in [(1, 152.4, {'1':'TAP_SCL', '6':'RD_LVSCL'}),
                              (2, 213.36, {'3':'TAP_SDA', '4':'RD_LVSDA'}),
                              (3, 269.24, {'2':'GND', '5':'+3V3'})]:
            c.part(s, 'SCHMITT', 'SN74LVC2G17', (x,190.5), pins, ref='U30', unit=unit)
        c.part(s, 'C0402', '100n', (304.8,190.5), {'1':'+3V3','2':'GND'}, ref='C200')
    else:
        # DDC snoop: pass FETs keep the 5 V DDC bus off the 3.3 V-only LV_DDC pins
        c.part(s, 'NFET', '2N7002', (152.4, 190.5), {'1': '+3V3', '2': 'RD_LVSCL', '3': 'MUX_SCL'},
               fields={'Function': 'DDC snoop SCL'})
        c.part(s, 'NFET', '2N7002', (213.36, 190.5), {'1': '+3V3', '2': 'RD_LVSDA', '3': 'MUX_SDA'},
               fields={'Function': 'DDC snoop SDA'})
    t = c.table(s, 40.64, 226.06, rows=7, colw=55.88)
    t.add('R0402', '4k7' if diagnostic else '10k', 'DMX_HPD', 'RD_HPDIN')
    t.add('R0402', '220k', 'MUX_HPD', 'GND')
    t.add('R0402', '20k', 'RD_MODE', 'GND', dnp=True)
    for sig in ('SCL','SDA'):
        if diagnostic:
            t.add('R0402', '220k', 'GND', 'TAP_'+sig)
        else:
            t.add('R0402', '10k', '+3V3', 'RD_LV'+sig, dnp=True)
    t.skip(2)
    for k in range(4):
        t.add('C0402', '100n', rail, 'GND')            # TDP0604 VCC pins
    t.add('C0402', '1u', rail, 'GND')
    t.add('C0805', '10u', rail, 'GND')
    t.add('C0402', '100n', rail, 'GND')                # TDP0604 VIO
    for k in range(2):
        t.add('C0402', '100n', '+3V3', 'GND')            # L4, demux
    t.add('C0402', '1u', '+3V3', 'GND')
    for p, net in (() if diagnostic else straps):                                # Phase 0: every strap pin up/down
        t.add('R0402', '1k', '+3V3', net, dnp=True)
        t.add('R0402', '1k', net, 'GND', dnp=True)
    for net in ('MUX_EN', 'SEL_F', 'HPD_KILL'):
        c.part(s, 'TP', 'TP', (330.2 + 25.4 * ('MUX_EN', 'SEL_F', 'HPD_KILL').index(net), 228.6), {'1': net},
               hide_value=True)

    return s


def diagnostics(s):
    # Allocate these last to preserve the existing assembly designators.
    s.text('Bench access: hold NRST low before driving J9. 3V3 logic only. Leave straps open for I2C.',
           (38.1, 299.72))
    pins = ('GND', 'NRST', 'I2C1_SCL', 'I2C1_SDA', 'TDP_EN', 'HPD_KILL',
            'MUX_EN', 'DMX_EN', 'SEL_OUT', 'GND', 'RD_VCC', '+3V3')
    c.part(s, 'HDR2x6', 'AUX', (76.2, 337.82), {str(i): n for i, n in enumerate(pins, 1)}, dnp=True)
    t = c.table(s, 162.56, 320.04, rows=4, colw=60.96)
    t.add('R0402', '0R', '+3V3', 'RD_VCC')
    c.flag(s, (162.56, 350.52), 'RD_VCC')  # fed via the populated jumper
    for line in ('SCL', 'SDA'):
        t.add('R0402', '0R', 'MUX_' + line, 'TAP_' + line)
    t.skip(1)
    for net in ('RD_EQ0', 'RD_EQ1'):
        for rail in ('RD_VCC', 'GND'):
            t.add('R0402', '1k', rail, net, dnp=True)
    probes = ['RD_HPDIN', 'MUX_HPD', 'GND', 'MUX_SCL', 'MUX_SDA', 'GND']
    for port in ('IN3', 'OUTA', 'OUTB'):
        probes.extend([port + '_SCL', port + '_SDA', 'GND'])
    for k, net in enumerate(probes):
        c.part(s, 'TP', 'TP', (304.8 + k % 5 * 40.64, 312.42 + k // 5 * 22.86),
               {'1': net}, hide_value=True)


def output_sheet(diagnostic=False):
    s = d.sheet('Outputs', 'out.kicad_sch', 'OUT-A (monitor), OUT-B (capture), sink +5 V switches', paper='A2')
    s.text('Sink +5 V from 5V_SYS through TPS2553 (ILIM 100k: ~264 mA typ). No DDC pull-ups by default '
           '(DNP 10k to 5V_OUTx). CEC 27k pull-up DNP.', (25.4, 20.32))
    for i, (o, lbl) in enumerate((('A', 'OUT-A MONITOR'), ('B', 'OUT-B CAPTURE'))):
        x0 = 50.8 + i * 254.0
        p = 'OUT' + o
        v5 = '5V_OUT' + o
        c.hdmi(s, (x0, 91.44), p, v5, ref='J%d' % (201 + i), label=lbl)
        c.tpd4e(s, (x0 + 76.2, 71.12), p, ('D2', 'D1'))
        c.tpd4e(s, (x0 + 76.2, 106.68), p, ('D0', 'CK'))
        c.srv05(s, (x0 + 76.2, 142.24), p, v5)
        c.part(s, 'TPS2553', 'TPS2553', (x0 + 20.32, 185.42),
               {'1': '+5V', '2': 'GND', '3': 'OUT5V_EN_' + o, '4': 'OUT5V_FLT_' + o, '5': p + '_ILIM', '6': v5})
        t = c.table(s, x0 - 20.32, 210.82, rows=6, colw=55.88)
        t.add('R0402', '100k', p + '_ILIM', 'GND')
        t.add('C0402', '1u', '+5V', 'GND')
        t.add('C0805', '10u', v5, 'GND')
        t.add('R0402', '82k' if diagnostic else '5k1', p + '_HPD', 'OUT_HPD_' + o)
        t.add('R0402', '82k' if diagnostic else '15k', 'OUT_HPD_' + o, 'GND')
        t.add('C0402', '100n', v5, 'GND')
        t.add('R0402', '10k', v5, p + '_SCL', dnp=True)
        t.add('R0402', '10k', v5, p + '_SDA', dnp=True)
        t.add('R0402', '27k', '+3V3', p + '_CEC', dnp=True)


def mcu_sheet():
    s = d.sheet('MCU', 'mcu.kicad_sch', 'STM32G071 controller, debug, buttons, pull defaults', paper='A2')
    s.text('Pull defaults (R9): HPD_KILL killed, TDP_EN low (redriver reset), MUX_EN low (tree isolated, R7), '
           'SEL_* = IN 0 -> OUT-A, DMX_EN on, OUT5V_EN on, LED_OE off.', (25.4, 20.32))
    pins = {'1': 'EXP_INT_R', '2': 'BTN_NEXT', '3': 'BTN_OUT', '4': '+3V3', '5': '+3V3', '6': '+3V3', '7': 'GND',
            '8': 'SPARE0', '9': 'SPARE1', '10': 'NRST',
            '11': 'SEL_L0', '12': 'SEL_L1', '13': 'SEL_L2', '14': 'SEL_R0', '15': 'SEL_R1', '16': 'SEL_R2',
            '17': 'SEL_F', '18': 'MUX_EN', '19': 'DMX_EN', '20': 'HPD_KILL', '21': 'TDP_EN',
            '22': 'OUT_HPD_A', '23': 'OUT_HPD_B', '24': 'LED_LATCH', '25': 'LED_SCK', '26': 'LED_OE', '27': 'LED_DAT',
            '28': 'SEL_OUT', '29': 'USART1_TX', '30': 'LED_STATUS', '31': 'LED_OUTA', '32': 'USART1_RX',
            '33': 'SPARE2', '34': 'SPARE3', '35': 'SWDIO', '36': 'SWCLK', '37': None,
            '38': 'LED_OUTB', '39': 'OUT5V_FLT_A', '40': None, '41': 'OUT5V_FLT_B',
            '42': 'OUT5V_EN_A', '43': 'OUT5V_EN_B', '44': 'EXP_INT_L', '45': 'I2C1_SCL', '46': 'I2C1_SDA',
            '47': None, '48': None}
    c.part(s, 'MCU', 'STM32G071CBT6', (101.6, 129.54), pins)
    t = c.table(s, 205.74, 40.64, rows=18, colw=55.88)
    for net in ('SEL_L0', 'SEL_L1', 'SEL_L2', 'SEL_F', 'DMX_EN', 'HPD_KILL', 'OUT5V_EN_A', 'OUT5V_EN_B',
                'OUT5V_FLT_A', 'OUT5V_FLT_B', 'EXP_INT_L', 'EXP_INT_R', 'LED_OE', 'BTN_NEXT', 'BTN_OUT', 'NRST'):
        t.add('R0402', '10k', '+3V3', net)
    for net in ('SEL_R0', 'SEL_R1', 'SEL_R2', 'SEL_OUT', 'MUX_EN', 'TDP_EN'):
        t.add('R0402', '1k' if net == 'MUX_EN' else '10k', net, 'GND')
    t.add('R0402', '10k', '+3V3', 'MUX_EN', dnp=True)
    t.add('R0402', '4k7', '+3V3', 'I2C1_SCL')
    t.add('R0402', '4k7', '+3V3', 'I2C1_SDA')
    t.add('C0402', '100n', 'NRST', 'GND')
    t.add('C0402', '100n', '+3V3', 'GND')
    t.add('C0402', '100n', '+3V3', 'GND')
    t.add('C0402', '100n', '+3V3', 'GND')                # VREF+
    t.add('C0402', '1u', '+3V3', 'GND')
    t.add('C0805', '4u7', '+3V3', 'GND')
    # status LEDs
    for net, col, kind, r in (('LED_STATUS', 'white', 'LED0603', '150R'), ('LED_OUTA', 'green', 'LED0805', '150R'),
                              ('LED_OUTB', 'green', 'LED0805', '150R')):
        t.add('R0402', r, net, net + '_A')
        t.add(kind, col, net + '_A', 'GND')
    # host reset: FT231XS CBUS0 (EEPROM: GPIO) -> N-FET -> NRST
    c.part(s, 'NFET', '2N7002', (330.2, 66.04), {'1': 'FT_CBUS0_G', '2': 'GND', '3': 'NRST'},
           fields={'Function': 'host reset'})
    t.add('R0402', '0R', 'FT_CBUS0', 'FT_CBUS0_G')
    t.add('R0402', '100k', 'FT_CBUS0_G', 'GND')
    # buttons (SW_MEC_5G: 1-2 and 3-4 joined)
    for k, (net, name) in enumerate((('BTN_NEXT', 'NEXT'), ('BTN_OUT', 'OUT'), ('NRST', 'RESET'))):
        c.part(s, 'BTN', 'TS-1187A', (330.2 + k * 30.48, 104.14), {'1': net, '2': net, '3': 'GND', '4': 'GND'},
               fields={'Function': name})
    # debug connectors
    c.part(s, 'SWD10', 'SWD', (340.36, 160.02), {'1': '+3V3', '2': 'SWDIO', '3': 'GND', '4': 'SWCLK', '5': 'GND',
                                                 '6': None, '7': None, '8': None, '9': 'GND', '10': 'NRST'})
    c.part(s, 'JSTSH3', 'SWD-SH', (406.4, 154.94), {'1': 'SWCLK', '2': 'GND', '3': 'SWDIO'},
           fields={'Function': 'Raspberry Pi Debug Connector'})
    c.part(s, 'HDR1x6', 'SWD-2.54', (452.12, 154.94), {'1': '+3V3', '2': 'SWDIO', '3': 'SWCLK', '4': 'NRST',
                                                      '5': 'GND', '6': 'USART1_TX'}, dnp=True)
    c.part(s, 'HDR1x6', 'SPARE', (497.84, 154.94), {'1': 'SPARE0', '2': 'SPARE1', '3': 'SPARE2', '4': 'SPARE3',
                                                   '5': '+3V3', '6': 'GND'}, dnp=True)
    for k, net in enumerate(('+3V3', 'GND', 'NRST', 'SWDIO', 'SWCLK', 'USART1_TX', 'USART1_RX', 'I2C1_SCL',
                             'I2C1_SDA')):
        c.part(s, 'TP', 'TP', (330.2 + (k % 6) * 25.4, 215.9 + (k // 6) * 25.4), {'1': net}, hide_value=True)


def usb_sheet():
    s = d.sheet('USB', 'usb.kicad_sch', 'USB-C, FT231XS USB-UART (self-powered)', paper='A3')
    s.text('VBUS only senses (FT231XS RESET#). EEPROM: product HDMI-MUX16, CBUS0 = GPIO (MCU reset), '
           'CBUS1 RXLED#, CBUS2 TXLED#. Program before connecting the MCU UART (blank CBUS0 = TXDEN).',
           (25.4, 20.32))
    c.part(s, 'USBC', 'USB-C', (50.8, 101.6),
           {'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND', 'A4': 'VBUS', 'A9': 'VBUS', 'B4': 'VBUS',
            'B9': 'VBUS', 'A5': 'USB_CC1', 'B5': 'USB_CC2', 'A6': 'USB_DP', 'B6': 'USB_DP', 'A7': 'USB_DM',
            'B7': 'USB_DM', 'A8': None, 'B8': None, 'SH': 'GND'})
    c.part(s, 'USBLC6', 'USBLC6-2SC6', (132.08, 76.2),
           {'1': 'USB_DP', '6': 'USB_DP', '3': 'USB_DM', '4': 'USB_DM', '5': 'VBUS', '2': 'GND'})
    c.part(s, 'FT231XS', 'FT231XS', (226.06, 101.6),
           {'1': 'FT_DTR', '2': 'FT_RTS', '3': '+3V3', '4': 'USART1_TX', '5': None, '6': 'GND', '7': None,
            '8': None, '9': None, '10': 'FT_TXLED', '11': 'FT_DP', '12': 'FT_DM', '13': 'FT_3V3OUT',
            '14': 'FT_RESET_N', '15': '+3V3', '16': 'GND', '17': 'FT_RXLED', '18': 'FT_CBUS0', '19': 'FT_CBUS3',
            '20': 'USART1_RX'})
    t = c.table(s, 40.64, 172.72, rows=6, colw=55.88)
    t.add('R0402', '5k1', 'USB_CC1', 'GND')
    t.add('R0402', '5k1', 'USB_CC2', 'GND')
    t.add('R0402', '22R', 'USB_DP', 'FT_DP')
    t.add('R0402', '22R', 'USB_DM', 'FT_DM')
    t.add('R0402', '10k', 'VBUS', 'FT_RESET_N')
    t.add('R0402', '15k', 'FT_RESET_N', 'GND')
    t.add('C0402', '1u', 'VBUS', 'GND')
    t.add('R0402', '0R', 'FT_3V3OUT', '+3V3')
    t.add('C0402', '100n', 'FT_3V3OUT', 'GND')
    t.add('C0402', '100n', '+3V3', 'GND')
    t.add('C0402', '100n', '+3V3', 'GND')
    t.add('C0805', '4u7', '+3V3', 'GND')
    t.add('R0402', '470R', '+3V3', 'FT_TXLED_A')
    t.add('LED0805', 'yellow', 'FT_TXLED_A', 'FT_TXLED')
    t.add('R0402', '470R', '+3V3', 'FT_RXLED_A')
    t.add('LED0805', 'yellow', 'FT_RXLED_A', 'FT_RXLED')
    c.flag(s, (25.4, 76.2), 'VBUS')
    for k, net in enumerate(('FT_DTR', 'FT_RTS', 'FT_CBUS0', 'FT_CBUS3')):
        c.part(s, 'TP', 'TP', (304.8 + k * 25.4, 165.1), {'1': net}, hide_value=True)


def power_sheet(holes=10, fids=5):
    s = d.sheet('Power', 'power.kicad_sch', '5 V barrel jack input, 3.3 V LDO', paper='A3')
    s.text('5V_IN (jack, centre +) -> AO4407A reverse-polarity P-FET -> +5V (5V_SYS). SMBJ5.0A after the FET '
           'so a reversed supply is blocked, not clamped.', (25.4, 20.32))
    c.part(s, 'JACK', '5V 5.5/2.1', (40.64, 76.2), {'1': '5V_IN', '2': 'GND', '3': None})
    c.part(s, 'PFET_SO8', 'AO4407A', (101.6, 68.58),
           {'1': '+5V', '2': '+5V', '3': '+5V', '4': 'PFET_G', '5': '5V_IN', '6': '5V_IN', '7': '5V_IN',
            '8': '5V_IN'}, rot=270)
    c.part(s, 'SMBJ', 'SMBJ5.0A', (152.4, 88.9), {'1': '+5V', '2': 'GND'}, rot=90)
    c.part(s, 'LDL1117', 'LDL1117S33R', (213.36, 76.2), {'3': '+5V', '2': '+3V3', '1': 'GND'})
    t = c.table(s, 40.64, 127.0, rows=6, colw=55.88)
    t.add('R0402', '10k', 'PFET_G', 'GND')
    t.add('C0805', '22u', '+5V', 'GND')
    t.add('C0402', '100n', '+5V', 'GND')
    t.add('C0805', '10u', '+5V', 'GND')
    t.add('C0805', '10u', '+3V3', 'GND')
    t.add('C0805', '22u', '+3V3', 'GND')
    t.add('C0402', '100n', '+3V3', 'GND')
    t.add('R0402', '1k', '+3V3', 'PWR_LED_A')
    t.add('LED0603', 'red', 'PWR_LED_A', 'GND')
    for k, net in enumerate(('5V_IN', '+5V', '+3V3', 'GND', 'GND')):
        c.part(s, 'TP', 'TP', (40.64 + k * 25.4, 190.5), {'1': net}, hide_value=True)
    for k in range(holes):
        c.part(s, 'HOLE', 'M3', (40.64 + k * 25.4, 228.6), {'1': 'GND'}, hide_value=True)
    for k, net in enumerate(('GND', '+5V')):
        c.flag(s, (304.8 + k * 25.4, 190.5), net)
    for k in range(fids):
        c.part(s, 'FID', 'FID', (205.74 + k * 20.32, 228.6), {}, hide_value=True)


def build():
    power_sheet()
    usb_sheet()
    mcu_sheet()
    input_sheet('L')
    tree_sheet('L')
    core = core_sheet(diagnostic=True)
    output_sheet(diagnostic=True)
    tree_sheet('R')
    input_sheet('R')
    diagnostics(core)


if __name__ == '__main__':
    build()
    os.makedirs(HW, exist_ok=True)
    g = d.write(HW, 'HDMI-MUX16 16:2 HDMI 2.0 switch')
    write_project(HW, 'hdmi-mux16')
    print('sheets:', len(d.sheets), 'global nets:', len(g))
