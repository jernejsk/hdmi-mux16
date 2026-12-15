# HDMI-MUX16

**Main rev B pilot** — [bring-up, simulation limits and acceptance tests](docs/main-bringup.md).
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

Use the committed routed board for the pilot. Regenerating placement or routing overwrites
the reviewed copper. The router is heuristic and may need manual routing to finish.
Run the checks and export again after any changes.

```
python3 gen/mkfp.py            # project footprints (only after a footprint change)
python3 gen/main_sch.py        # schematic
python3 gen/main_pcb.py        # placement, TMDS routing, escapes, GND vias, planes
python3 gen/main_route.py      # everything else (gen/grouter.py, takes a while)
python3 gen/main_finish.py     # silkscreen, outer pours, GND stitching
python3 gen/drcfilter.py hw/main/hdmi-mux16.kicad_pcb
python3 gen/check_ground.py    # retest without outer ground pours
python3 gen/jlc_rot.py         # CPL rotations against JLCPCB's footprints (both boards)
python3 gen/qualify.py         # routed lengths, lane mapping and models (needs ngspice)
python3 -m unittest discover -s bench
python3 gen/fab.py             # fab/main/
python3 gen/check_release.py   # audit BOM, placements and Gerber zip
```

Archived Phase 0 recipe, unqualified with the current generators (run `gen/main_pcb.py` first: it reuses the main board's TMDS routing code and length
compensation):

```
python3 gen/p0_sch.py
python3 gen/p0_pcb.py
python3 gen/main_route.py --p0
python3 gen/p0_finish.py
python3 gen/drcfilter.py hw/phase0/hdmi-mux16-p0.kicad_pcb
python3 gen/fab.py --p0
```

`gen/jlc_rot.py` reads JLCPCB footprints downloaded with
`easyeda2kicad --footprint --symbol --lcsc_id=<LCSC> --output <dir>/<LCSC>/lib`.
