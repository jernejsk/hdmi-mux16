# Rev B 4K60 input and return-path sensitivity

At 5.94 Gbit/s per data lane, the simulated worst **unequalized** opening
falls much more with cable loss than it improves with closer return vias.
Start with IN0 D2 for the first 4K60 test, then check all routes. Include
IN7 D2 for reflections and D0/D1 for the central via transitions. Exercise
adjacent inputs with independent content. Compare direct and switched links
with the same cables, read SCDC counters and sweep EQ as described in the
[pilot procedure](main-bringup.md). This sweep uses the revised return-via positions. See the [plane checks](design-note.md#crossover-plane-check) for the copper bridges.

## Results

Worst values across 48 input/data-lane combinations, with a 50 ps source
edge, no cable, 0.85 pF per switch and 0.5 pF per via. Frequency metrics
are at 2.97 GHz. Each column takes its own worst case.

| Return model | Loss (dB) | Return loss (dB) | Common mode (dB) | Crosstalk (dB) | Eye opening |
| --- | ---: | ---: | ---: | ---: | ---: |
| Routed, 4 mm radius | 9.37 | 3.51 | −42.4 | −40.2 | 34.5% |
| Routed, 7 mm radius | 9.38 | 3.51 | −43.3 | −40.2 | 34.5% |
| Extra hypothetical returns | 9.35 | 3.51 | −44.4 | −41.9 | 34.8% |
| Zero via inductance and capacitance | 8.19 | 3.84 | −49.8 | zero | 40.8% |

Small return loss means strong reflection. The very low 3.51 dB estimate
depends heavily on the assumed switch discontinuities. Prioritize obtaining
measured channel S-parameters before treating it as a physical result.
With 0.5/0.25 pF and 1.0/0.8 pF switch/via assumptions, worst loss changes
to 4.93 and 11.71 dB respectively. All figures include the RX termination.

The central D0 and D1 differential via loops at the U16 end are about 0.90 nH
each in this model, falling to 0.87 nH with closer returns. Equal and opposite
currents largely return through the other conductor. Ground spacing can
matter more for imbalance, common mode, EMI and coupling. The extra-return
case adds a ground barrel 0.75 mm from each transition along the normal to
the via row. This is a sensitivity experiment without a clearance check.

Minimum eye opening versus matched input cable loss at 2.97 GHz, holding
the switch and via assumptions at 0.85 and 0.5 pF:

| Source 10–90% rise | 0 dB | 3 dB | 6 dB |
| --- | ---: | ---: | ---: |
| 50 ps | 34.5% | 18.4% | 0.2% |
| 80 ps | 30.5% | 15.2% | −2.4% |

A nonpositive result means no guaranteed opening under the model's
independent worst-case symbol patterns before EQ. It does not predict
loss of lock. These are fractions of the ideal matched input swing, not
HDMI mask margins. The model omits the active redriver, output mux,
output cable, sink, jitter and actual TMDS encoding constraints.

## Cable, impedance and equalization sensitivity

The [channel sweep](qualification/channel.csv) uses seed 16 and 64 draws per
input and data lane. Each draw uses one odd-mode line (45–55 Ω, 5.6–6.4 ps/mm,
0.008–0.014 dB/mm at 3 GHz), 0.5–1 pF per switch, 0.25–0.8 pF per via,
one connector (0.3–1.2 nH and 0.2–0.8 pF), a 50–80 ps edge and 0–6 dB cable
loss at 2.97 GHz. Each switch resistance varies independently between
typical and maximum for its selected port. These uniform ranges explore
sensitivity. They carry no probability of production yield.

The 5th, median and 95th percentile losses are 6.96, 10.80 and 14.91 dB.
A generic unity-DC shelf with a 4.5 GHz pole gives the following results.
The model uses TI's termination and omits active redriver saturation, noise,
jitter and other lanes. Boost values refer to 2.97 GHz and have no direct
mapping to TI register codes.

| Boost | 5th percentile signed opening | Closed cases of 3,072 |
| --- | ---: | ---: |
| 0 dB | 1.5% | 83 |
| 4 dB | 17.9% | 0 |
| 8 dB | 22.9% | 0 |
| 12 dB | 12.0% | 21 |

Sweep EQ in both directions. Check short cables for overequalization and
long cables for loss. Keep the lowest stable setting with margin.

## Reproduction and limits

Download TI's [SNLM259 archive](https://www.ti.com/lit/zip/snlm259).
The study used SHA-256
`1416732ff0d8eac460d0888b556876513c9668baf96bd7b362837c890ac65dcb`.
Only the passive input file is read. No TI executable is loaded.

```
OPENBLAS_NUM_THREADS=1 python3 gen/crossover.py /path/to/snlm259.zip
OPENBLAS_NUM_THREADS=1 python3 gen/channel.py /path/to/snlm259.zip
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
  is inferred. Bench measurements remain necessary
  to assess detailed crossover behavior.

## Local 3D crossover model

The openEMS 0.0.35 model extracts the eight TMDS strips, all 16 transitions
and nearby ground barrels from each board. Local non-ground vias cut circular
antipads in ideal continuous reference sheets. Sideband copper, detailed zone
boundaries, packages, solder mask, copper loss and surface roughness are omitted.
The board is 1.6 mm thick with 0.1 mm reference spacing, relative permittivity
4.2 and conductivity 0.012 S/m. The domain has eight-cell lateral absorbing
boundaries and conducting lids 1 mm above and below the board.

Drive one pair at a time with opposite Gaussian pulses. All ports have 50 Ω
shunts to L2. The [field results](qualification/field.csv) divide each output
voltage difference by the driven input difference at 2.97 GHz. Imbalance uses
the driven output sum in the numerator. These finite-window ratios include
reflections and cannot substitute for de-embedded S-parameters. Compare both
meshes and the change in through response between 0.7 and 0.9 ns windows.

| XY mesh | Board | Weakest through | Largest coupling | D0 imbalance |
| --- | --- | ---: | ---: | ---: |
| 75 µm | a66c5b01c2af | −0.60 dB | −40.67 dB | −45.52 dB |
| 75 µm | 7ab9730d013f | −0.56 dB | −41.06 dB | −37.86 dB |
| 50 µm | a66c5b01c2af | −0.95 dB | −40.47 dB | −56.20 dB |
| 50 µm | 7ab9730d013f | −0.92 dB | −43.34 dB | −47.05 dB |

Both meshes show lower peak coupling and higher D0 imbalance with the new
stitches. The D0 sum-to-difference ratio increases by 7.7–9.1 dB. Measure
both polarities simultaneously and compare their sum and difference near
U16 using matched probes. Inspect D0, D2 and clock first. Use a test fixture
or a suitable differential probe to avoid adding stubs.

The clock through result changes by 0.35 dB with mesh refinement, much
more than its 0.04 dB change between boards. D2 through even changes direction
between meshes. Window sensitivity is at most 0.003 dB. The data support
retaining the shorter physical return paths for pilot testing, with no
claim of improved insertion loss or verified HDMI compliance.

openEMS reported unused polygon primitives. The report independently samples
the strip and land geometry at mesh edge midpoints and checks that every input
reaches exactly its expected output. This detects gross opens and shorts in
the sampled copper. It cannot verify the solver's internal discretization.
Several runs reached the timestep cap before the −50 dB energy target.
The report rejects traces shorter than 0.9 ns or with final voltages over
1% of the global peak. A stable time window cannot establish spatial convergence.

Reproduce with KiCad Python, NumPy and `openEMS` on PATH. The baseline
already includes the earlier plane-web repair.

```bash
work=$(mktemp -d)
git show a66c5b01c2af:hw/main/hdmi-mux16.kicad_pcb > "$work/before.kicad_pcb"
cp hw/main/hdmi-mux16.kicad_pcb "$work/after.kicad_pcb"
for mesh in .075 .05; do
  for rev in before after; do
    steps=15000
    if [ "$mesh" = .075 ] && [ "$rev" = after ]; then steps=9000; fi
    for pair in 0 1 2 3; do
      python3 gen/field.py "$work/$rev.kicad_pcb" "$work/em-$rev-$mesh-$pair" \
        --pair "$pair" --step "$mesh" --steps "$steps"
    done
  done
done
python3 gen/field_report.py "$work"
```
