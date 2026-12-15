import unittest

import numpy as np

from crossover import DIFF, F, NY, bank, eye, line


class CrossoverTest(unittest.TestCase):
    def test_matched_line(self):
        v, i = line(np.eye(8), np.eye(8), 100)
        np.testing.assert_allclose(v, i)
        self.assertAlmostEqual(20*np.log10(abs(v[NY, 0, 0])), np.sqrt(F[NY]/3), places=4)

    def test_symmetric_return(self):
        points = np.column_stack((np.arange(8), np.zeros(8)))
        g = np.array([[.5, 1.]])
        L, _ = bank(points, g, 'actual', 0)
        # Equal and opposite pair currents give zero net ground current.
        self.assertAlmostEqual(2*(DIFF.T @ L @ DIFF)[0, 0], .64*np.log(1/.15))

    def test_no_crosstalk(self):
        vertical, phase = eye(np.broadcast_to(np.eye(4), (len(F), 4, 4)))
        self.assertTrue(np.all(vertical > .98))
        self.assertTrue(np.all(phase > .9))


if __name__ == '__main__':
    unittest.main()
