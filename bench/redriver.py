#!/usr/bin/env python3
"""Rev B J9 bench setup. Isolate the HDMI path and hold the MCU in reset first."""
import argparse
import subprocess
import sys


def plan(eq, ratio):
    # Register, write mask, data. TI SLLSFJ8A section 8.6.1.
    yield 0x09, 0x07, 0x01    # force PD, keep HPD power management
    yield 0x0a, 0xb4, 0 if ratio == 'auto' else 4  # straight lanes, HPD termination
    yield 0x0d, 0xff, 0xa2    # linear, DC coupling, 0 dB DC gain, automatic termination
    yield 0x0e, 0x3c, 0x04    # 3G CTLE for 1.4 and 6G for 2.0
    yield 0x10, 0x03, 0       # external DDC path, LV snoop only
    for reg in (0x15, 0x17, 0x19):
        yield reg, 0x0f, eq
    if ratio != 'auto':
        yield 0x20, 2, 2 if ratio == '40' else 0
    yield 0x09, 0x07, 0


def configure(bus, eq, ratio):
    rev = bus.read(8)
    if rev != 3:
        raise ValueError(f'Unexpected REV_ID {rev:#04x}, check bus and device before writing')
    try:
        for reg, mask, data in plan(eq, ratio):
            # Avoid echoing either write-one reset bit.
            old = bus.read(reg) & (0x3f if reg == 9 else 0xff)
            value = (old & ~mask) | data
            bus.write(reg, value)
            if bus.read(reg) & mask != data:
                raise ValueError(f'Readback failed at {reg:#04x}')
    except BaseException:
        try:
            bus.write(9, 1)
        except Exception:
            print('Could not confirm power-down. Hold TDP_EN low.', file=sys.stderr)
        raise


class LinuxBus:
    def __init__(self, number):
        self.cmd = ['i2ctransfer', '-y', str(number)]

    def read(self, reg):
        return int(subprocess.check_output(self.cmd + ['w1@0x5c', hex(reg), 'r1'],
                                            text=True, timeout=2).strip(), 0)

    def write(self, reg, value):
        subprocess.run(self.cmd + ['w2@0x5c', hex(reg), hex(value)], check=True, timeout=2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bus', type=int, help='Linux I2C bus, omit to print a dry run')
    parser.add_argument('--eq', type=int, choices=range(16), required=True)
    parser.add_argument('--ratio', choices=['auto', '10', '40'], default='auto',
                        help='auto snoops SCDC, 10 and 40 override the clock ratio for diagnosis')
    args = parser.parse_args()
    if args.bus is None:
        for reg, mask, value in plan(args.eq, args.ratio):
            print(f'reg {reg:#04x} mask {mask:#04x} data {value:#04x}')
    else:
        configure(LinuxBus(args.bus), args.eq, args.ratio)
        print('Configuration verified. Check source power before enabling the tree.')
