# HDMI-MUX16

**Main rev B pilot** — [bring-up, simulation limits and acceptance tests](docs/main-bringup.md).
The current PCB requires ADC-based HPD sensing on PB10 and PB11.
[Threshold code](fw/hpd.h) is provided for integration into the controller firmware.
Do not order the archived rev A boards. Their redriver channel mapping is incorrect.

Passive 16-input, 2-output HDMI 2.0 switch for a board farm: a TS3DV642 mux tree, a TDP0604 linear
redriver and a TS3DV642 output demux, controlled by an STM32G071 behind an FT231XS USB-UART.

- [3D views of rev B](docs/renders/README.md)
- [docs/spec.md](docs/spec.md): design specification
- [docs/design-note.md](docs/design-note.md): stackup, TMDS lengths, deviations, parts
- [docs/pinmap.md](docs/pinmap.md): MCU pins, I2C devices, LED chain, select logic for the firmware
- [docs/phase0-test.md](docs/phase0-test.md): Phase 0 board bring-up and exit tests

## Layout

| Path | Content |
| --- | --- |
| `hw/main/` | Main board KiCad project (`hdmi-mux16.kicad_pro`) |
| `hw/phase0/` | Phase 0 test board KiCad project (`hdmi-mux16-p0.kicad_pro`) |
| `hw/lib/` | Project symbols, footprints and 3D models |
| `fab/main/`, `fab/phase0/` | JLCPCB files: gerbers zip, BOM, CPL, fab notes, schematic PDF, renders |
| `gen/` | Generators: everything under `hw/` and `fab/` is produced by these scripts |

## Regenerating

Needs KiCad 10 (`kicad-cli`, `pcbnew` Python module), numpy, Pillow and a C compiler (`cc`: the
router builds `gen/grt.c` into `hw/<board>/build/`).

### Verify and export the reviewed pilot

The fabrication source is the committed `hw/main/hdmi-mux16.kicad_pcb`. Preserve
its manual routing when exporting. Use KiCad 10.0.9 for plot comparison.
Qualification also requires ngspice. See [the crossover study](docs/crossover.md)
for the optional TI receiver model.

```sh
python3 -m unittest discover -s bench
cc -std=c11 -Wall -Wextra -Werror fw/test_hpd.c -o /tmp/test_hpd && /tmp/test_hpd
python3 gen/test_grouter.py
python3 gen/test_fab.py
python3 gen/test_crossover.py
python3 gen/drcfilter.py hw/main/hdmi-mux16.kicad_pcb
python3 gen/check_ground.py
python3 gen/qualify.py
python3 gen/check_release.py   # compare existing plots to a fresh export
```

After an intentional change, run `python3 gen/fab.py` to replace the main
fabrication files and repeat the audit. Use `--no-stock` for offline export.

### Recreate the power and HPD updates

The routed board in commit `6ad04f69d67f` records the baseline including all
manual repairs. Replay the subsequent copper edits in a scratch directory.
KiCad may assign new UUIDs to the added tracks.

```sh
work=$(mktemp -d)
git show 6ad04f69d67f:hw/main/hdmi-mux16.kicad_pcb > "$work/hdmi-mux16.kicad_pcb"
cp hw/main/hdmi-mux16.kicad_pro "$work/"
python3 gen/revb_feed.py "$work/hdmi-mux16.kicad_pcb"
mkdir "$work/adc"
cp hw/main/hdmi-mux16.kicad_pro "$work/adc/"
python3 gen/revb_hpd.py "$work/hdmi-mux16.kicad_pcb" "$work/adc/hdmi-mux16.kicad_pcb"
```

### Replay the final pilot edits

For the reviewed HPD, DDC and return-via changes, start from the routed
ADC revision. The CSV records each removed and added track or via in nm.
The script also replaces the two snoop FETs, updates R82 and refills the zones.

```sh
work=$(mktemp -d)
git show a66c5b01c2af:hw/main/hdmi-mux16.kicad_pcb > "$work/hdmi-mux16.kicad_pcb"
cp hw/main/hdmi-mux16.kicad_pro "$work/"
python3 gen/pilot.py "$work/hdmi-mux16.kicad_pcb" hw/main/hdmi-mux16.kicad_sch
```

See [the crossover study](docs/crossover.md) for the openEMS comparison
and the 3,072 channel tolerance cases.

### Generate a new layout

Run only in a separate working copy. These steps overwrite the reviewed
layout. Routing from scratch is heuristic. The new route will require
its own power feed, manual cleanup and qualification.

```sh
python3 gen/mkfp.py          # only after a footprint change
python3 gen/main_sch.py
python3 gen/main_pcb.py
python3 gen/main_route.py
python3 gen/main_finish.py
```

The Phase 0 schematic, PCB and manufacturing package are frozen at
`43b909661f1c`, with a warning in the fabrication notes. Do not order them.

`gen/jlc_rot.py` reads JLCPCB footprints downloaded with
`easyeda2kicad --footprint --symbol --lcsc_id=<LCSC> --output <dir>/<LCSC>/lib`.
