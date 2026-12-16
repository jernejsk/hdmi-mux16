# Rev B 4K60 input and return-path sensitivity

At 5.94 Gbit/s per data lane, the simulated worst **unequalized** opening
falls much more with cable loss than it improves with closer return vias.
Start with IN0 D2 for the first 4K60 test, then check all routes. Include
IN7 D2 for reflections and D0/D1 for the central via transitions. Exercise
adjacent inputs with independent content. Compare direct and switched links
with the same cables, read SCDC counters and sweep EQ as described in the
[pilot procedure](main-bringup.md). This sweep uses the revised return-via positions. See the [plane checks](design-note.md#crossover-plane-check) for the residual slots.

## Results

Worst values across 48 input/data-lane combinations, with a 50 ps source
edge, no cable, 0.85 pF per switch and 0.5 pF per via. Frequency metrics
are at 2.97 GHz. Each column takes its own worst case.

| Return model | Loss (dB) | Return loss (dB) | Common mode (dB) | Crosstalk (dB) | Eye opening |
| --- | ---: | ---: | ---: | ---: | ---: |
| Routed, 4 mm radius | 9.39 | 3.51 | −46.8 | −38.5 | 34.0% |
| Routed, 7 mm radius | 9.39 | 3.51 | −47.2 | −38.5 | 34.0% |
| Extra hypothetical returns | 9.36 | 3.51 | −51.0 | −40.0 | 34.4% |
| Zero via inductance and capacitance | 8.20 | 3.83 | −49.8 | zero | 40.8% |

Small return loss means strong reflection. The very low 3.51 dB estimate
depends heavily on the assumed switch discontinuities. Prioritize obtaining
measured channel S-parameters before treating it as a physical result.
With 0.5/0.25 pF and 1.0/0.8 pF switch/via assumptions, worst loss changes
to 4.97 and 11.71 dB respectively. All figures include the RX termination.

The central D0 and D1 differential via loops at the U16 end are about 1.00 nH
each in this model, falling to 0.94 nH with closer returns. Equal and opposite
currents largely return through the other conductor. Ground spacing can
matter more for imbalance, common mode, EMI and coupling. The extra-return
case adds a ground barrel 0.75 mm from each transition along the normal to
the via row. This is a sensitivity experiment without a clearance check.

Minimum eye opening versus matched input cable loss at 2.97 GHz, holding
the switch and via assumptions at 0.85 and 0.5 pF:

| Source 10–90% rise | 0 dB | 3 dB | 6 dB |
| --- | ---: | ---: | ---: |
| 50 ps | 34.0% | 18.0% | −0.1% |
| 80 ps | 30.0% | 14.9% | −2.7% |

A nonpositive result means no guaranteed opening under the model's
independent worst-case symbol patterns before EQ. It does not predict
loss of lock. These are fractions of the ideal matched input swing, not
HDMI mask margins. The model omits the active redriver, output mux,
output cable, sink, jitter and actual TMDS encoding constraints.

## Reproduction and limits

Download TI's [SNLM259 archive](https://www.ti.com/lit/zip/snlm259).
The study used SHA-256
`1416732ff0d8eac460d0888b556876513c9668baf96bd7b362837c890ac65dcb`.
Only the passive input file is read. No TI executable is loaded.

```
OPENBLAS_NUM_THREADS=1 python3 gen/crossover.py /path/to/snlm259.zip
python3 gen/test_crossover.py
```

Compare the generated files in `hw/main/build/qualification/` with
[all cases](qualification/crossover.csv), [via loops](qualification/loops.csv)
and [cable sweeps](qualification/stress.csv).

- Each of the eight conductors uses its own KiCad lengths before, between
  and after the via banks. The line and switch assumptions follow the
  [pilot model](main-bringup.md#tmds). TI's [switch model](https://www.ti.com/lit/zip/scdm158)
  is encrypted for HSPICE and was not used. TI's rx_term.s4p supplies
  input reflection and forward transfer, assuming ports 1/3 to 2/4
  per its low-frequency through paths. Complex samples are interpolated
  linearly and held below 10 MHz with a real DC value.
- Each bank uses a logarithmic parallel-wire inductance matrix with
  1.6 mm height, 0.15 mm radius and actual XY spacing. Ground currents
  minimize magnetic energy subject to zero total current. The isolated
  pair limit is 0.4 h ln(D/r) nH with dimensions in mm. This approximation
  excludes plane resonances, antipad fields, mutual coupling between
  banks and coupled traces. The radius sweep tests local truncation only.
  Crosstalk is the largest other-pair differential transfer into a data
  lane. Common mode uses normalized sum and difference waves.
- A 256 UI FFT at 32 samples/UI uses a 20 GHz cutoff. A Gaussian edge
  shapes a one-bit NRZ pulse. At each phase the strongest positive cursor
  is reduced by the absolute sum of all remaining sampled taps, including
  aggressors and a conservatively independent clock lane. The best phase
  gives the reported vertical opening. Positive phase fraction counts
  passing samples, not a standardized eye width. Cable attenuation and
  phase both scale with the square root of frequency. No cable length
  is inferred. A 3D field solve and bench measurements remain necessary
  to assess detailed crossover behavior.
