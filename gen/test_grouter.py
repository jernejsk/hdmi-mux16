"""Small A* regressions for through vias and the L3 routing exclusions."""
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pcbnew
import grouter as gr


class LayerTest(unittest.TestCase):
    def path(self, layers, exclusion=0, destination=0):
        with patch.object(gr, 'LAYERS', layers), TemporaryDirectory() as work:
            r = gr.Router.__new__(gr.Router)
            r.build = work
            r.g = gr.Grid(5, 3)
            r.hardc, r.esc = {}, {}
            r.novc = r.penc = None
            board = pcbnew.BOARD()
            r.nets = {'test': pcbnew.NETINFO_ITEM(board, 'test', 1)}
            r.params = lambda net: (.15, .5, .3, 1)
            r.g.hard[0, :, 50] = 3
            if destination == 0:
                r.g.hard[1, :, 50] = 3
            if len(layers) == 3:
                r.g.hard[2, :, :] = exclusion
            src = [(0,) + r.g.caps((1, 1.5), (1, 1.5), .01)]
            dst = [(destination,) + r.g.caps((4, 1.5), (4, 1.5), .01)]
            return r.search('test', src, dst, False)

    def test_island_margin(self):
        import numpy as np
        import main_finish
        grid = gr.Grid.__new__(gr.Grid)
        grid.nx, grid.ny = 2561, 3611
        layer = np.zeros((grid.ny, grid.nx), np.uint8)
        layer[3000, 1600] = 3
        layer[3000, 1601] = 2
        gr.protect_island(grid, layer)
        self.assertEqual(layer[3000, 1601], 3)
        self.assertEqual(layer[3000, 1600], 3)
        self.assertEqual(layer[3000, 1660], 4)
        self.assertEqual(layer[3000, 1661], 0)
        self.assertEqual(layer[3421, 1500], 0)
        with patch.object(main_finish, 'CTRL', (10, 10, 12, 12)):
            gr.protect_island(grid, layer)
            self.assertEqual(layer[180, 260], 4)

    def test_expansion_budget(self):
        from types import SimpleNamespace
        g = SimpleNamespace(hard=SimpleNamespace(size=27_700_000))
        self.assertEqual(gr.expansion_budget(g, gr.WIN), 1_400_000)
        self.assertEqual(gr.expansion_budget(g, None), 110_800_000)

    def test_internal_bridge(self):
        outer = (pcbnew.F_Cu, pcbnew.B_Cu)
        self.assertIsNone(self.path(outer))
        self.assertTrue(self.path(outer, destination=1))
        layers = outer + (pcbnew.In2_Cu,)
        self.assertIn(2, {p[0] for p in self.path(layers)})
        self.assertIsNone(self.path(layers, exclusion=4))
        self.assertTrue(self.path(layers, exclusion=4, destination=1))
        self.assertIsNone(self.path(layers, exclusion=3, destination=1))


if __name__ == '__main__':
    unittest.main()
