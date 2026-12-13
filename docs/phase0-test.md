# Phase 0 bring-up and exit tests

Board: `hw/phase0/` (see the design note, "Phase 0 test board"). Exit criteria: spec, "Phase 0 test
board". SW1 positions are numbered as on the silkscreen legend; "safe" = every switch OFF.

## Bring-up

1. Fit nothing extra. All SW1 switches OFF. Apply 5 V at the barrel jack.
   - PWR LED on.
   - +5V and 3V3 probe points read 5 V and 3.3 V.
   - Supply current is a few mA: the PWR LED plus quiescent current, with the redriver in reset and
     the tree disabled.
2. Plug a monitor into OUT-A. Measure at OUT-A pin 18: 5 V. Turn SW1-7 ON and the 5 V goes away.
   Turn it back OFF.
3. Read the TDP0604 over J3 (Qwiic / STEMMA QT pinout, 3.3 V) at 7-bit address 0x5C. In the
   safe state TDP_EN is low, which holds the device in reset. Turn SW1-2 (TDP ON) ON and it
   answers.
4. Turn SW1-1 (TREE ON) and SW1-3 (HPD ON) ON.
   - The monitor's HPD reaches IN2: check the HPD probe at IN3 after SW1-4 ON, or at IN2's pin 19.
   - The redriver leaves power-down.
5. Program the redriver:
   - LANE_SWAP: register 0x0A bit 7 (`pinmap.md`).
   - Linear mode and the EQ setting under test: see the TDP0604 datasheet register map.

## Exit tests

| Test (spec) | Setup | Record |
| --- | --- | --- |
| 4K60 RGB 8-bit, 10 min | DUT on IN3 (SW1-4 ON), monitor on OUT-A | SCDC character error counters, read by the source |
| EQ either side | Same, step the EQ register down and up until errors appear | Passing EQ range; choose the middle |
| 4K60 into ROCK 5B+ via OUT-B | SW1-5 ON | Capture stable, SCDC errors at the source |
| 1080p60, 4K30 | Same path | Errors |
| Sink switch at 4K60 | Toggle SW1-5 while streaming | DUT re-reads EDID, scrambling resumes, recovery < 3 s |
| Isolation | DUT off, SW1-3 OFF (HPD killed) or SW1-2 OFF, both sinks powered | DUT pins: TMDS, DDC, HPD, +5 V < 0.3 V. TDP0604 input impedance: no 50 Ω to 3.3 V, measured at J103 |
| DDC rise time | Scope on the SCL / SDA probes at IN3 and OUT-A / OUT-B, EDID read at 100 kHz | Rise time ≤ 1 µs. If not, fit the 10 kΩ DNP pull-ups on the output |

Other checks:

- **Neighbour leakage:** a second DUT on IN2 driving TMDS with HPD low (forced output) while IN3
  runs 4K60. The SCDC counters must not move.
- **Pin-strap mode:** fit the MODE / EQ strap footprints to compare the strapped EQ levels with
  I2C control.

## Using an external controller

Turn every SW1 switch OFF and drive the lines through J2 (CTRL). The pinout is printed on the
silkscreen. Every line keeps its pull resistor, so an undriven line falls back to the safe state.
