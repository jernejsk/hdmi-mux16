import unittest

from redriver import configure


class Model:
    def __init__(self, fail=False):
        self.regs = {8: 3, 9: 1, 10: 0x88, 14: 0x3f}
        self.writes = []
        self.fail = fail

    def read(self, reg):
        return self.regs.get(reg, 0)

    def write(self, reg, value):
        if not (self.fail and reg == 0x17):
            self.regs[reg] = value
        self.writes.append((reg, value))


class TestRedriver(unittest.TestCase):
    def test_sweep(self):
        for eq in range(16):
            for ratio in ('auto', '10', '40'):
                b = Model()
                configure(b, eq, ratio)
                self.assertEqual(b.writes[0], (9, 1))
                self.assertEqual(b.writes[-1], (9, 0))
                self.assertEqual(b.read(10), 8 if ratio == 'auto' else 12)
                self.assertEqual(b.read(13), 0xa2)
                self.assertEqual(b.read(14), 7)
                self.assertEqual(b.read(32), 2 if ratio == '40' else 0)
                for reg in (21, 23, 25):
                    self.assertEqual(b.read(reg), eq)

    def test_bad_readback(self):
        b = Model(True)
        with self.assertRaises(ValueError):
            configure(b, 5, 'auto')
        self.assertEqual(b.writes[-1], (9, 1))
        self.assertNotIn((9, 0), b.writes)

    def test_wrong_chip(self):
        b = Model()
        b.regs[8] = 0xff
        with self.assertRaises(ValueError):
            configure(b, 5, 'auto')
        self.assertFalse(b.writes)
