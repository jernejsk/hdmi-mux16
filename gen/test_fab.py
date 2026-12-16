"""Release preflight must not replace any files on a missing rotation."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import fab


class Preflight(unittest.TestCase):
    def test_unknown_rotation(self):
        with tempfile.TemporaryDirectory() as work:
            fab.select('main')
            dest = Path(work)
            files = ['bom_jlc.csv', 'cpl_jlc.csv', 'hdmi-mux16-gerbers.zip']
            for name in files:
                (dest/name).write_text('prior')
            with (patch.object(fab, 'select'), patch.object(fab, 'FAB', work),
                  patch.object(fab, 'JLC_ROT', {}), patch.object(fab, 'gerbers') as plot,
                  patch.object(fab, 'run'), patch.object(fab.subprocess, 'run'),
                  patch('sys.argv', ['fab.py'])):
                with self.assertRaisesRegex(SystemExit, 'Missing CPL rotation'):
                    fab.main()
                plot.assert_not_called()
            self.assertEqual({f.name: f.read_text() for f in dest.iterdir()}, {n: 'prior' for n in files})


if __name__ == '__main__':
    unittest.main()
