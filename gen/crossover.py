"""4K60 pre-redriver sensitivity. Run from repo root with TI SNLM259 ZIP as argument."""
import csv
import sys
import zipfile
from pathlib import Path

import numpy as np
from qualify import board, chain, length, pcbnew, LANES

RATE = 5.94  # Gbit/s
BITS, OS = 256, 32
N = BITS * OS
F = np.fft.rfftfreq(N, 1 / (RATE * OS))
F = F[F <= 20]
W = (2j * np.pi * F)[:, None, None]
NY = BITS // 2
NETS = ['MUX_' + l + p for l in LANES for p in 'PN']
DIFF = np.kron(np.eye(4), [[1.], [-1.]]) / np.sqrt(2)
COMMON = abs(DIFF)
OUT = Path('hw/main/build/qualification')


def receiver(path):
    with zipfile.ZipFile(path) as z:
        name, = [n for n in z.namelist() if n.lower().endswith('/rx_term.s4p')]
        data = z.read(name).decode().splitlines()
    assert data[0].split() == '# GHz S MA R 50'.split()
    raw = np.fromstring(' '.join(data[1:]), sep=' ').reshape(-1, 33)
    assert np.all(np.diff(raw[:, 0]) > 0) and raw[-1, 0] >= F[-1]
    s = (raw[:, 1::2] * np.exp(1j*np.deg2rad(raw[:, 2::2]))).reshape(-1, 4, 4)
    # TI unilateral model: board ports 1,3 and observation ports 2,4.
    assert abs(s[0, 1, 0]) > .95 and abs(s[0, 3, 2]) > .95 and abs(s[0, 0, 1]) < .01
    def block(row):
        m = np.zeros((len(F), 8, 8), complex)
        for i in range(2):
            for j in range(2):
                v = np.interp(F, raw[:, 0], s[:, 2*i+row, 2*j])
                v[0] = v[0].real
                for k in range(0, 8, 2):
                    m[:, k+i, k+j] = v
        return m
    return block(0), block(1)


def geometry():
    gnd, rows = [], [[] for _ in NETS]
    bottom = np.zeros(8)
    for t in board.GetTracks():
        n = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            p = t.GetPosition()
            xy = [pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)]
            if n == 'GND':
                gnd.append(xy)
            if n in NETS:
                assert abs(pcbnew.ToMM(t.GetDrillValue()) - .3) < .001
                rows[NETS.index(n)].append(xy)
        elif n in NETS and t.GetLayer() == pcbnew.B_Cu:
            bottom[NETS.index(n)] += pcbnew.ToMM(t.GetLength())
    assert all(len(r) == 2 for r in rows) and min(bottom) > 0
    a, b = np.array([sorted(r, reverse=True) for r in rows]).transpose(1, 0, 2)
    assert np.ptp(a[:, 0]) < .001 and np.ptp(b[:, 1]) < .001
    # U16 input escape length from via row to pad along routed top copper.
    last = np.zeros(8)
    for t in board.GetTracks():
        if (t.GetNetname() in NETS and t.Type() == pcbnew.PCB_TRACE_T
                and t.GetLayer() == pcbnew.F_Cu and max(t.GetStart().y, t.GetEnd().y) <= round(b[0, 1]*1e6) + 1):
            last[NETS.index(t.GetNetname())] += pcbnew.ToMM(t.GetLength())
    return a, b, np.array(gnd), bottom, last


def bank(xy, ground, case, axis):
    # Logarithmic parallel-wire approximation. Eliminate ground currents
    # by minimizing magnetic energy at zero total signed current.
    gap = np.linalg.norm(xy[:, None] - ground, axis=2)
    g = ground[gap.min(axis=0) <= (7 if case == 'radius7' else 4)]
    if case == 'closer':
        g = np.vstack([g, xy + np.eye(2)[axis] * .75])
    pts = np.vstack([xy, g])
    d = np.linalg.norm(pts[:, None]-pts, axis=2)
    np.fill_diagonal(d, .15)
    L = .2 * 1.6 * np.log(100 / d)  # nH, arbitrary reference cancels
    h = len(g)
    A = np.block([[L[8:, 8:], np.ones((h, 1))], [np.ones((1, h)), np.zeros((1, 1))]])
    currents = np.linalg.solve(A, -np.vstack([L[8:, :8], np.ones((1, 8))]))[:-1]
    T = np.vstack([np.eye(8), currents])
    effective = T.T @ L @ T
    assert np.allclose(T.sum(axis=0), 0) and np.linalg.eigvalsh(effective).min() > 0
    return effective, gap.min(axis=1)


def line(v, i, mm):
    # Current is normalized by 50 ohms. Propagate voltage/current matrices upstream.
    gamma = W*.006 + .01*np.sqrt(F[:, None, None]/3)/8.686
    phase = gamma*np.asarray(mm).reshape(1, -1, 1)
    fwd = (v+i)*np.exp(phase)/2
    rev = (v-i)*np.exp(-phase)/2
    return fwd+rev, fwd-rev


def lump(v, i, z, pf):
    v = v + z @ i / 100
    i = i + W * (.05*pf) * v
    return v + z @ i / 100, i


def simulate(rx, bottom, last, banks, n, cap, via_pf):
    refl, thru = rx
    v, i = np.eye(8)+refl, np.eye(8)-refl
    path = chain(n)
    ports = [((n >> j) & 1) ^ int(n < 8) for j in range(3)] + [int(n < 8)]
    def lengths(prefix):
        return np.array([length[prefix + net[3:]] for net in NETS])
    first = lengths('MUX') - last - bottom
    assert min(first) > 0 and min(last) > 0
    v, i = line(v, i, last)
    v, i = lump(v, i, W*banks[1], via_pf)
    v, i = line(v, i, bottom)
    v, i = lump(v, i, W*banks[0], via_pf)
    v, i = line(v, i, first)
    for prefix, port in reversed(list(zip(path[:-1], ports, strict=True))):
        v, i = lump(v, i, np.eye(8)*(6.5, 8.2)[port], cap)
        v, i = line(v, i, lengths(prefix))
    incident = np.linalg.solve((v+i)/2, np.broadcast_to(DIFF, (len(F), 8, 4)))
    out = thru @ incident
    return DIFF.T @ out, COMMON.T @ out, DIFF.T @ ((v-i)/2 @ incident)


def eye(h, rise_ps=50):
    # Unit NRZ pulse, Gaussian 50 ps 10-90% rise time. Sum worst-case
    # symbol-spaced tails across all lanes, allowing independent aggressor data.
    pulse = np.fft.rfft(np.r_[np.ones(OS), np.zeros(N-OS)])[:len(F)]
    pulse *= np.exp(-.5*(2*np.pi*F*rise_ps*.001/2.563)**2)
    p = np.fft.irfft(h*pulse[:, None, None], n=N, axis=0).reshape(BITS, OS, 4, 4)
    main = np.diagonal(p, axis1=2, axis2=3)
    margin = 2*main.max(axis=0) - abs(p).sum(axis=(0, 3))
    return margin.max(axis=0), (margin > 0).mean(axis=0)


def db(x):
    return 20*np.log10(np.maximum(abs(x), 1e-14))


def run(path):
    rx = receiver(path)
    a, b, ground, bottom, last = geometry()
    rows, loops, stress = [], [], []
    for case in ('actual', 'closer', 'radius7', 'ideal'):
        banks = []
        for axis, xy in enumerate((a, b)):
            L, gap = bank(xy, ground, case, axis)
            if case == 'ideal':
                L *= 0
            banks.append(L)
            for k, lane in enumerate(LANES):
                loops.append([case, axis+1, lane, *gap[2*k:2*k+2], 2*(DIFF.T @ L @ DIFF)[k, k]])
        for n in range(16):
            for cap, via in ((.85, .5), (.5, .25), (1., .8)):
                h, cm, refl = simulate(rx, bottom, last, banks, n, cap, 0 if case == 'ideal' else via)
                opening, width = eye(h)
                for k, lane in enumerate(LANES):
                    if lane == 'CK':
                        continue
                    rows.append([case, n, lane, cap, via if case != 'ideal' else 0,
                                 -db(h[NY,k,k]), -db(refl[NY,k,k]), db(cm[NY,k,k]),
                                 db(np.max(abs(np.delete(h[NY,k], k)))), opening[k], width[k]])
    banks = [bank(xy, ground, 'actual', axis)[0] for axis, xy in enumerate((a, b))]
    for n in range(16):
        for via in (.25, .5, .8):
            h, _, _ = simulate(rx, bottom, last, banks, n, .85, via)
            for cable_db in (0, 3, 6):
                # Matched skin-effect attenuation with corresponding dispersion.
                cable = np.exp(-(1+1j)*cable_db/8.686*np.sqrt(F/2.97))
                for rise in (50, 80):
                    opening, width = eye(h*cable[:, None, None], rise)
                    for k, lane in enumerate(LANES):
                        if lane != 'CK':
                            stress.append([n, lane, via, cable_db, rise, opening[k], width[k]])
    for name, header, data in [
            ('stress', 'input,lane,via_pF,cable_dB,rise_ps,eye_fraction,positive_phase_fraction', stress),
            ('crossover', 'case,input,lane,switch_pF,via_pF,loss_dB,return_loss_dB,common_dB,xtalk_dB,eye_fraction,positive_phase_fraction', rows),
            ('loops', 'case,bank,lane,actual_gnd_P_mm,actual_gnd_N_mm,loop_nH', loops)]:
        with (OUT / (name+'.csv')).open('w', newline='') as f:
            w = csv.writer(f, lineterminator='\n')
            w.writerow(header.split(','))
            w.writerows([[round(float(x), 6) if isinstance(x, float) else x for x in r] for r in data])
    print('case, switch pF, worst loss, min return loss, max common, max xtalk, min eye, min width')
    for case in ('actual', 'closer', 'radius7', 'ideal'):
        for cap in (.5, .85, 1.):
            x = np.array([r[5:] for r in rows if r[0] == case and r[3] == cap])
            print(case, cap, np.round([op(col) for op, col in zip((max,min,max,max,min,min), x.T)], 4))


if __name__ == '__main__':
    run(sys.argv[1])
