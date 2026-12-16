"""Reproducible 5.94 Gb/s tolerance sweep. SI units except GHz, mm, pF and nH."""

import sys
import numpy as np
from crossover import F, NY, NETS, OS, N, OUT, receiver, geometry, bank, db
from qualify import length, chain, save


def evaluate(path):
    rng = np.random.default_rng(16)
    refl, thru = receiver(path)
    a, b, ground, bottom, last = geometry()
    loops = [bank(x, ground, "actual", i)[0] for i, x in enumerate((a, b))]
    rows = []
    for n in range(16):
        for lane in ("D0", "D1", "D2"):
            idx = NETS.index("MUX_" + lane + "P")

            # Odd-mode approximation of one pair. Matrix model in crossover.py
            # treats simultaneous aggressors separately.
            def odd(s):
                return 0.5 * (
                    s[:, idx, idx] + s[:, idx + 1, idx + 1] - s[:, idx + 1, idx] - s[:, idx, idx + 1]
                )

            def mm(port):
                return np.mean([length[port + "_" + lane + pol] for pol in "PN"])

            def loop(m):
                return 0.5 * (m[idx, idx] + m[idx + 1, idx + 1] - 2 * m[idx, idx + 1])

            count = 64

            def draw(lo, hi):
                return rng.uniform(lo, hi, (count, 1))

            z, delay, loss = draw(45, 55), draw(0.0056, 0.0064), draw(0.008, 0.014)
            cap, via, cable = draw(0.5, 1.0), draw(0.25, 0.8), draw(0, 6)
            contact, pin = draw(0.3, 1.2), draw(0.2, 0.8)
            rise = draw(50, 80)
            s = 2j * np.pi * F

            def line(v, i, mm):
                g = mm * (loss * np.sqrt(F / 3) / 8.686 + s * delay)
                c, h = np.cosh(g), np.sinh(g)
                return c * v + h * i * z / 50, c * i + h * v * 50 / z

            def lump(v, i, r, pf):
                # normalized current, symmetric T model
                v = v + i * r / 100
                i = i + v * s * pf * 0.05
                return v + i * r / 100, i

            v, i = 1 + odd(refl), 1 - odd(refl)
            end = last[idx : idx + 2].mean()
            back = bottom[idx : idx + 2].mean()
            v, i = line(v, i, end)
            v, i = lump(v, i, s * loop(loops[1]), via)
            v, i = line(v, i, back)
            v, i = lump(v, i, s * loop(loops[0]), via)
            v, i = line(v, i, mm("MUX") - end - back)
            ports = [((n >> j) & 1) ^ int(n < 8) for j in range(3)] + [int(n < 8)]
            for port, select in reversed(list(zip(chain(n)[:-1], ports, strict=True))):
                v, i = lump(v, i, draw(*((6.5, 9.5), (8.2, 10.5))[select]), cap)
                v, i = line(v, i, mm(port))
            v, i = lump(v, i, 0.05 + s * contact, pin)
            h = odd(thru) * 2 / (v + i) * np.exp(-(1 + 1j) * cable / 8.686 * np.sqrt(F / 2.97))
            pulse = np.fft.rfft(np.r_[np.ones(OS), np.zeros(N - OS)])[: len(F)]
            raw = h * pulse * np.exp(-0.5 * (2 * np.pi * F * rise * 0.001 / 2.563) ** 2)
            margins = []
            for boost in (0, 4, 8, 12):
                # Illustrative DC-unity shelf set to the specified gain at Nyquist.
                pole = 4.5
                zero = 2.97 / np.sqrt(10 ** (boost / 10) * (1 + (2.97 / pole) ** 2) - 1)
                eq = (1 + 1j * F / zero) / (1 + 1j * F / pole)
                symbols = np.fft.irfft(raw * eq, n=N).reshape(count, -1, OS)
                margins.append((2 * symbols.max(axis=1) - abs(symbols).sum(axis=1)).max(axis=1))
            for k in range(count):
                rows.append(
                    [
                        n,
                        lane,
                        k,
                        *[
                            round(float(x[k]), 5)
                            for x in [
                                z[:, 0],
                                delay[:, 0],
                                loss[:, 0],
                                cap[:, 0],
                                via[:, 0],
                                contact[:, 0],
                                pin[:, 0],
                                cable[:, 0],
                                rise[:, 0],
                                -db(h[:, NY]),
                                *margins,
                            ]
                        ],
                    ]
                )
    save(
        "channel",
        "input lane sample Z_ohm ns_mm dB_mm switch_pF via_pF contact_nH pin_pF cable_dB rise_ps loss_dB eye0 eye4 eye8 eye12".split(),
        rows,
    )
    data = np.array([r[-5:] for r in rows])
    print("loss and signed eye margins p5 p50 p95", np.percentile(data, [5, 50, 95], axis=0))
    print(
        "closed eye counts",
        (data[:, 1:] <= 0).sum(axis=0),
        "all settings",
        (data[:, 1:].max(axis=1) <= 0).sum(),
    )


if __name__ == "__main__":
    evaluate(sys.argv[1])
