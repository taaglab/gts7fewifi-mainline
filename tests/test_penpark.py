# SPDX-License-Identifier: GPL-2.0-only
import importlib.machinery, importlib.util, pathlib, unittest
_l = importlib.machinery.SourceFileLoader("p", str(pathlib.Path(__file__).with_name("gts7fe-penpark")))
p = importlib.util.module_from_spec(importlib.util.spec_from_loader("p", _l)); _l.exec_module(p)
PEN, RUB = p.TOOLS


class ParkerTests(unittest.TestCase):
    def feed(self, k, code, value, now):
        k.feed(p.EV_KEY, code, value, now)

    def test_parks_after_delay_and_ignores_its_own_events(self):
        k = p.Parker()
        self.feed(k, PEN, 1, 0.0); self.feed(k, PEN, 0, 1.0)
        self.assertFalse(k.due(1.1))
        self.assertTrue(k.due(1.0 + p.DELAY))
        self.feed(k, PEN, 1, 1.4); self.feed(k, PEN, 0, 1.45)      # our hover coming back
        self.assertFalse(k.due(100.0))                            # no loop
        self.feed(k, PEN, 1, 101.0); self.feed(k, PEN, 0, 102.0)  # the real pen again
        self.assertTrue(k.due(103.0))

    def test_return_within_delay_cancels(self):
        k = p.Parker()
        self.feed(k, PEN, 0, 1.0); self.feed(k, PEN, 1, 1.1)
        self.assertFalse(k.due(5.0))

    def test_eraser_parks_as_eraser(self):
        k = p.Parker()
        self.feed(k, RUB, 0, 1.0)
        self.assertTrue(k.due(2.0))
        self.assertEqual(k.tool, RUB)


if __name__ == "__main__":
    unittest.main()
