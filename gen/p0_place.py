"""HDMI-MUX16 Phase 0: escapes and placement of everything except the TMDS path.

The TMDS devices sit at their main board coordinates. Power entry along the bottom edge, DIP switch
and CTRL header in the right column, probe points next to the signals they measure.
"""
from main_place import (by_sheet, comp_on, escapes, fiducials, near_pin, place_core,  # noqa: F401
                        place_outputs_sb)
from place import Placer, init_grid, maze

TDP_GROUPS = (['28', '25', '24', '22', '21'],)     # same fixed escape as the main board


def holes(pcb, W, H):
    m = 3.5
    for k, (x, y) in enumerate([(m, m), (W - m, m), (m, H - m), (W - m, H - m)]):
        pcb.put('H%d' % (k + 1), x, y, 0)


def place_inputs(pl):
    pcb = pl.pcb
    for n in (2, 3):
        c = 15.0 + 21.0 * n
        i = 'IN%d_' % n
        srv = comp_on(pcb, i + 'SCL', '1', 'SRV05-4')
        sx, sy = (17.0, c - 4.0) if n % 2 == 0 else (15.5, c - 9.5)
        x, y, _ = pl.place(srv, sx, sy, rots=(90, 270), radius=5)
        rh = [r for r, p in pcb.refs_on(i + 'HPD') if r.startswith('R')][0]
        r5a = [r for r, p in pcb.refs_on(i + '5V') if r.startswith('R')][0]
        r5b = [r for r, p in pcb.refs_on(i + '5VS') if r.startswith('R') and r != r5a][0]
        c5 = [r for r, p in pcb.refs_on(i + '5VS') if r.startswith('C')][0]
        for k, ref in enumerate((rh, r5a, r5b, c5)):
            pl.place(ref, x + 2.6, y - 1.5 + k * 1.0, rots=(0, 90), radius=5)


def place_tree_caps(pl):
    pcb = pl.pcb
    c100, c1u = by_sheet(pcb, '/Tree/', '100n'), by_sheet(pcb, '/Tree/', '1u')
    for m, c in zip(('M1L0', 'M1L1', 'M2L0', 'M3L', 'M3R'), c100):
        x, y = pcb.pos(pcb.mux(m))
        sx = -1 if m == 'M3R' else 1
        pl.place(c, x + 3.2 * sx, y - 7.0 * sx, rots=(0, 90), radius=6)
    for m, c in zip(('M1L0', 'M1L1'), c1u):
        x, y = pcb.pos(pcb.mux(m))
        pl.place(c, x + 3.2, y + 7.0, rots=(0, 90), radius=6)


def place_all(pcb, W, H):
    holes(pcb, W, H)
    for k, (x, y) in enumerate([(10.0, 3.5), (W - 3.5, 58.0), (10.0, H - 3.5)]):
        pcb.put('FID%d' % (k + 1), x, y, 0)
    g = init_grid(pcb, W, H)
    fail = []
    escapes(pcb, g, fail, tdp_groups=TDP_GROUPS)
    tdp = pcb.ref('MUX_HPD', '11')
    for p in ('29',):
        try:
            maze(pcb, g, tdp, p, skip=1.0, win=6.0)
        except RuntimeError as e:
            fail.append(str(e))
    pl = Placer(pcb, g)
    place_inputs(pl)
    place_tree_caps(pl)
    place_core(pl)
    place_outputs_sb(pl)
    fail += place_rest(pl, W, H)
    fail += sorted(r for r in pcb.fps if r not in pl.placed and r not in fail and
                   not r.startswith(('H', 'FID')) and pcb.pos(r) == (0.0, 0.0))
    return pl, fail


def place_rest(pl, W, H):
    pcb = pl.pcb
    miss = []

    def at(ref, x, y, rots=(0, 90), radius=6, box=None):
        if not pl.place(ref, x, y, rots=rots, radius=radius, box=box, must=False):
            miss.append(ref)

    def near(ref, ic, pin, out=2.5, rots=(0, 90), radius=6):
        if ic in miss or not (near_pin(pl, ref, ic, pin, out, rots, radius, None, must=False) or
                              near_pin(pl, ref, ic, pin, out, rots, radius + 4, None, must=False)):
            miss.append(ref)

    def on(net, pin=None, value=None):
        return comp_on(pcb, net, pin, value)

    def other(ref, skip=('GND', '+3V3', '+5V')):
        return [n for n in (pcb.net_of(ref, p) for p in pcb.pads_of(ref)) if n and n not in skip]

    # power entry, bottom edge
    jack = on('5V_IN', '1', '5V 5.5/2.1')
    pl.fixed(jack, 23.0, H - 10.65, 90)
    pl.g.mark_cy(17.0, H - 17.5, 25.5, H - 15.0)                       # "5V DC" above the jack
    q1, d1 = on('PFET_G', '4'), on('+5V', '1', 'SMBJ5.0A')
    ldo = on('+5V', '3', 'LDL1117S33R')
    bot = (16.0, 76.0, 48.0, H)
    at(q1, 30.0, H - 9.0, rots=(90, 0), box=bot)
    at(d1, 34.5, H - 9.0, rots=(90, 0), box=bot)
    at(ldo, 41.0, H - 8.0, rots=(90, 270), box=bot)
    pwr = by_sheet(pcb, '/Power/')
    plan = [('R1', q1, '4'), ('C1', q1, '1'), ('C3', ldo, '3'), ('C2', ldo, '3'), ('C5', ldo, '2'),
            ('C4', ldo, '2'), ('C6', ldo, '2')]
    for ref, ic, pin in plan:
        if ref in pwr:
            near(ref, ic, pin, radius=6)
    led = on('PWR_LED_A', '2')
    at(led, 10.0, H - 12.0, rots=(90,), radius=4)
    near([r for r, p in pcb.refs_on('PWR_LED_A') if r.startswith('R')][0], led, '2', out=2.2, rots=(90,), radius=3)
    # control column, right edge: CTRL header (top), DIP switch, I2C connector (bottom)
    hdr = on('MUX_EN', '1', 'CTRL')
    dip = [r for r, p in pcb.refs_on('MUX_EN') if r.startswith('SW')][0]
    at(hdr, W - 5.5, 30.0, rots=(0,), radius=6, box=(74.0, 15.0, W - 0.5, 60.0))
    at(dip, W - 6.5, 70.0, rots=(0,), radius=6, box=(74.0, 50.0, W - 0.3, 86.0))
    qw = on('I2C1_SCL', '4', 'I2C')
    pl.fixed(qw, W - 3.6, H - 14.0, 90)
    ctl = by_sheet(pcb, '/Control/')
    dip_pin = {pcb.net_of(dip, p): p for p in pcb.pads_of(dip) if p in '12345678' and len(p) == 1}
    for ref in ctl:
        if ref[0] != 'R' or ref in pl.placed:
            continue
        sig = other(ref)
        if sig and sig[0] in dip_pin:
            near(ref, dip, dip_pin[sig[0]], out=2.0, rots=(0,), radius=4)
    col = (55.0, 15.0, W - 1.0, H - 1.0)
    for k, ref in enumerate(r for r in ctl if r[0] == 'R' and r not in pl.placed):
        at(ref, W - 13.0, 30.0 + 1.2 * k, rots=(0, 90), radius=8, box=col)
    # TDP0604 strap footprints: left of the redriver
    tx, ty = pcb.pos(on('MUX_HPD', '11'))
    straps = [r for r in by_sheet(pcb, '/Core/') if r[0] == 'R' and r not in pl.placed]
    for k, ref in enumerate(straps):
        at(ref, tx - 9.0 - 1.4 * (k % 3), ty - 4.0 + 1.2 * (k // 3), rots=(90, 0), radius=8)
    # probe points next to what they measure
    for ref in sorted((r for r, c in pcb.comps.items() if r.startswith('TP') and r not in pl.placed),
                      key=lambda r: int(r[2:])):
        net = pcb.net_of(ref, '1')
        dev = [(r, p) for r, p in pcb.refs_on(net) if r != ref and not r.startswith(('TP', 'R', 'C'))]
        if net == 'GND':
            continue
        if net in ('+5V', '+3V3'):
            at(ref, 9.0 + 3.0 * ('+5V', '+3V3').index(net), H - 7.0, radius=4)
        elif dev:
            r, p = sorted(dev, key=lambda rp: rp[0][0] != 'D')[0]
            if not (near_pin(pl, ref, r, p, 3.5, (0,), 6, None, must=False) or
                    near_pin(pl, ref, r, p, 3.5, (0,), 12, None, must=False)):
                miss.append(ref)
        else:
            miss.append(ref)
    gnds = [r for r in pcb.comps if r.startswith('TP') and pcb.net_of(r, '1') == 'GND']
    spots = [(9.0, H - 3.5), (12.0, H - 3.5), pcb.pos(on('IN3_SCL', '1', 'SRV05-4'))] + \
        [pcb.pos(on('OUT%s_SCL' % o, '1', 'SRV05-4')) for o in 'AB'] + [pcb.pos(on('RD_HPDIN', '3', '2N7002'))]
    for ref, (x, y) in zip(gnds, spots):
        at(ref, x, y, radius=8)
    return [r for r in miss if r not in pl.placed]
