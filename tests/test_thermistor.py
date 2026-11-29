# SPDX-License-Identifier: GPL-2.0-only
import importlib.machinery, importlib.util, pathlib, unittest
_l = importlib.machinery.SourceFileLoader("th", str(pathlib.Path(__file__).with_name("gts7fe-thermistor")))
t = importlib.util.module_from_spec(importlib.util.spec_from_loader("th", _l)); _l.exec_module(t)


def kernel_reports(uv):
    """What mainline would report for a thermistor voltage."""
    ohms = t.R_PULLUP * uv / (t.VREF_UV - uv)
    return int(t.interp(ohms, sorted(t.KERNEL)))


class Tests(unittest.TestCase):
    def test_samsung_points_round_trip(self):
        for uv, tenths in t.SAMSUNG:
            if uv in (t.SAMSUNG[0][0], t.SAMSUNG[-1][0]):
                continue
            self.assertAlmostEqual(t.battery_c(kernel_reports(uv / t.STOCK_SCALE)), tenths / 10, delta=0.15)

    def test_100k_at_25c_is_about_25c(self):
        # half scale = 100k thermistor against the 100k pull-up
        self.assertAlmostEqual(t.battery_c(kernel_reports(t.VREF_UV / 2)), 25.0, delta=0.6)

    def test_agrees_with_the_generic_100k_table(self):
        for reported in (0, 10240, 25600, 40960, 51200, 61440):
            self.assertAlmostEqual(t.battery_c(reported), reported / 1024, delta=2.0)

    def test_reading_seen_on_hardware(self):
        self.assertTrue(21 < t.battery_c(23209) < 25)

    def test_out_of_range_is_none(self):
        self.assertIsNone(t.battery_c(10 ** 7))
        self.assertIsNone(t.battery_c(-10 ** 7))
        self.assertIsNone(t.battery_c(kernel_reports(1800000)))   # open sensor


if __name__ == "__main__":
    unittest.main()
