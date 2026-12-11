"""Circuit blocks shared by the main board and the Phase 0 board."""
from parts import PARTS, VALUES

LANES = ('D2', 'D1', 'D0', 'CK')          # TS3DV642 channel k carries LANES[k] on every device

# TS3DV642 pins: channel -> (P, N) for the common port and ports A/B, sideband per port
TS_COM = {0: ('5', '6'), 1: ('7', '8'), 2: ('10', '11'), 3: ('12', '13')}
TS_A = {0: ('38', '37'), 1: ('36', '35'), 2: ('34', '33'), 3: ('32', '31')}
TS_B = {0: ('29', '28'), 1: ('27', '26'), 2: ('25', '24'), 3: ('23', '22')}
TS_SB = {
    'com': {'SCL': '3', 'SDA': '4', 'HPD': '14', 'CEC': '15'},
    'A': {'CEC': '18', 'HPD': '19', 'SDA': '41', 'SCL': '42'},
    'B': {'CEC': '20', 'HPD': '21', 'SDA': '39', 'SCL': '40'},
}

# HDMI type A receptacle (Connector:HDMI_A)
HDMI_SIG = {'1': 'D2P', '3': 'D2N', '4': 'D1P', '6': 'D1N', '7': 'D0P', '9': 'D0N', '10': 'CKP', '12': 'CKN',
            '13': 'CEC', '15': 'SCL', '16': 'SDA', '19': 'HPD'}
HDMI_GND = ('2', '5', '8', '11', '17', 'SH')

# TDP0604 data pins
TDP_IN = {'D2': ('9', '10'), 'D1': ('12', '13'), 'D0': ('15', '16'), 'CK': ('18', '19')}
TDP_OUT = {'D2': ('40', '39'), 'D1': ('37', '36'), 'D0': ('34', '33'), 'CK': ('31', '30')}
# LANE_SWAP (CFG1 strap high or reg 0x0A bit 7): IN_D2 -> OUT_CLK, IN_D1 -> OUT_D0, IN_D0 -> OUT_D1,
# IN_CLK -> OUT_D2. The TS3DV642 common port is the mirror image of the TDP0604 input row, so
# lane l of the mux feeds the input pins that the swap sends to OUT_l; only P/N stays crossed.
TDP_IN_SWAP = {'CK': TDP_IN['D2'], 'D0': TDP_IN['D1'], 'D1': TDP_IN['D0'], 'D2': TDP_IN['CK']}

NO_BOM = ('TP', 'FID', 'HOLE', 'FLAG')


def tmds(prefix):
    """{lane+pol: net} for a TMDS port prefix."""
    return {l + p: '%s_%s%s' % (prefix, l, p) for l in LANES for p in 'PN'}


class Ctx:
    def __init__(self, design):
        self.d = design

    def part(self, sheet, kind, value, at, pins, rot=0, dnp=False, ref=None, fields=None, unit=1,
             hide_value=False):
        lib_id, fp, pfx = PARTS[kind]
        lcsc, mpn = VALUES[(kind, value)]
        ref = ref or self.d.next_ref(pfx)
        f = {}
        if lcsc:
            f['LCSC'] = lcsc
        if mpn:
            f['MPN'] = mpn
        f.update(fields or {})
        sheet.place(lib_id, ref, value, at, rot=rot, unit=unit, fields=f, pins=pins, dnp=dnp,
                    in_bom=kind not in NO_BOM, on_board=kind != 'FLAG', hide_value=hide_value, fp=fp)
        return ref

    def flag(self, sheet, at, net):
        return self.part(sheet, 'FLAG', 'PWR_FLAG', at, {'1': net}, hide_value=True)

    def table(self, sheet, x, y, rows=20, colw=50.8, rowh=7.62):
        return Table(self, sheet, x, y, rows, colw, rowh)

    def ts3dv642(self, sheet, at, com, a, b, en, sel, sb=None):
        """com/a/b: net prefix of the port (TMDS + sideband), or None for no connect.
        sb: optional {port: {sig: net}} overrides for sideband nets."""
        pins = {'1': '+3V3', '2': en, '16': '+3V3', '17': sel, '9': None, '30': None, '43': 'GND'}
        for port, tab, pfx in (('com', TS_COM, com), ('A', TS_A, a), ('B', TS_B, b)):
            for k, (p, n) in tab.items():
                pins[p] = '%s_%sP' % (pfx, LANES[k]) if pfx else None
                pins[n] = '%s_%sN' % (pfx, LANES[k]) if pfx else None
            for s, pin in TS_SB[port].items():
                net = (sb or {}).get(port, {}).get(s)
                pins[pin] = net if net else ('%s_%s' % (pfx, s) if pfx else None)
        return self.part(sheet, 'TS3DV642', 'TS3DV642', at, pins)

    def hdmi(self, sheet, at, prefix, v5, ref=None, label=None):
        pins = {n: '%s_%s' % (prefix, s) for n, s in HDMI_SIG.items()}
        pins.update({n: 'GND' for n in HDMI_GND})
        pins['14'] = None
        pins['18'] = v5
        return self.part(sheet, 'HDMI', 'HDMI_A', at, pins, ref=ref, fields={'Port': label or prefix})

    def srv05(self, sheet, at, prefix, vp):
        return self.part(sheet, 'SRV05', 'SRV05-4', at,
                         {'1': prefix + '_SCL', '3': prefix + '_SDA', '4': prefix + '_HPD', '6': prefix + '_CEC',
                          '5': vp, '2': 'GND'})

    def tpd4e(self, sheet, at, prefix, lanes, dnp=False):
        """Flow-through TMDS ESD on two lanes of a port (pads 1-10, 2-9, 4-7, 5-6 are joined)."""
        l1, l2 = lanes
        n = lambda l, p: '%s_%s%s' % (prefix, l, p)  # noqa: E731
        return self.part(sheet, 'TPD4E', 'TPD4E05U06', at,
                         {'1': n(l1, 'P'), '10': n(l1, 'P'), '2': n(l1, 'N'), '9': n(l1, 'N'),
                          '4': n(l2, 'P'), '7': n(l2, 'P'), '5': n(l2, 'N'), '6': n(l2, 'N'),
                          '3': 'GND', '8': 'GND'}, dnp=dnp)

    def tdp0604(self, sheet, at, inp, outp, en, hpd_in, hpd_out, scl, sda, lv_scl, lv_sda, straps=None,
                lane_swap=True):
        """straps: {pin: net or None} for the 4-level / 2-level strap pins (default: all floating)."""
        pins = {'1': '+3V3', '6': '+3V3', '20': '+3V3', '28': '+3V3', '14': '+3V3', '41': 'GND',
                '7': en, '11': hpd_out, '32': hpd_in, '21': scl, '22': sda, '24': lv_scl, '25': lv_sda,
                '26': None, '27': None, '3': None}
        for pin in ('2', '4', '5', '8', '17', '23', '29', '35', '38'):
            pins[pin] = None
        pins.update(straps or {})
        tin = TDP_IN_SWAP if lane_swap else TDP_IN
        for l in LANES:
            pins[tin[l][0]], pins[tin[l][1]] = '%s_%sP' % (inp, l), '%s_%sN' % (inp, l)
            pins[TDP_OUT[l][0]], pins[TDP_OUT[l][1]] = '%s_%sP' % (outp, l), '%s_%sN' % (outp, l)
        return self.part(sheet, 'TDP0604', 'TDP0604', at, pins)


class Table:
    """Column-wise placement of two-terminal parts (pin 1 left, pin 2 right)."""

    def __init__(self, ctx, sheet, x, y, rows, colw, rowh):
        self.c, self.s, self.x, self.y, self.rows, self.colw, self.rowh = ctx, sheet, x, y, rows, colw, rowh
        self.n = 0

    def add(self, kind, value, n1, n2, dnp=False, fields=None):
        col, row = divmod(self.n, self.rows)
        self.n += 1
        at = (self.x + col * self.colw, self.y + row * self.rowh)
        rot = 0 if kind.startswith('LED') else 90
        if kind.startswith('LED'):       # LED_Small: pin 1 = K, 2 = A; horizontal at rot 0
            pins = {'2': n1, '1': n2}    # n1 = anode side, n2 = cathode side
        else:
            pins = {'1': n1, '2': n2}
        return self.c.part(self.s, kind, value, at, pins, rot=rot, dnp=dnp, fields=fields)

    def skip(self, n=1):
        self.n += n
