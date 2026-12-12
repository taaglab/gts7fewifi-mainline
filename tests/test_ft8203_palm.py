# SPDX-License-Identifier: GPL-2.0-only
import importlib.machinery
import importlib.util
import pathlib
import unittest

_script = pathlib.Path(__file__).resolve().parent.parent / "rootfs/usr/local/libexec/gts7fe-ft8203-id.py"
_loader = importlib.machinery.SourceFileLoader("ft8203", str(_script))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("ft8203", _loader))
_loader.exec_module(m)

PEN, RUB = m.PEN_TOOLS
TOUCH = {0: (400, 800)}


class PalmRejectorTests(unittest.TestCase):
    def test_normal_touch_passes_without_pen(self):
        p = m.PalmRejector(cooldown=0.4)
        self.assertEqual(p.filter_contacts(TOUCH, 10.0), TOUCH)
        self.assertEqual(p.filter_contacts({}, 10.1), {})

    def test_touch_suppressed_while_pen_in_range(self):
        p = m.PalmRejector(cooldown=0.4)
        self.assertTrue(p.feed_pen_event(m.EV_KEY, PEN, 1, 10.0))
        self.assertEqual(p.filter_contacts(TOUCH, 10.05), {})
        self.assertEqual(p.filter_contacts(TOUCH, 10.50), {})

    def test_existing_touch_drops_when_pen_enters_range(self):
        p = m.PalmRejector(cooldown=0.4)
        self.assertEqual(p.filter_contacts(TOUCH, 10.0), TOUCH)
        self.assertTrue(p.feed_pen_event(m.EV_KEY, PEN, 1, 10.05, has_touch=True))
        self.assertTrue(p.wait_for_lift)
        self.assertEqual(p.filter_contacts(TOUCH, 10.06), {})

    def test_cooldown_bridges_i2c_dropouts(self):
        p = m.PalmRejector(cooldown=0.4)
        p.feed_pen_event(m.EV_KEY, PEN, 1, 10.0)
        p.feed_pen_event(m.EV_KEY, PEN, 0, 10.1)  # transient I2C dropout
        self.assertEqual(p.filter_contacts(TOUCH, 10.2), {})
        self.assertEqual(p.filter_contacts(TOUCH, 10.49), {})
        p.feed_pen_event(m.EV_KEY, PEN, 1, 10.3)  # pen recovers
        self.assertEqual(p.filter_contacts(TOUCH, 10.6), {})

    def test_resting_palm_stays_suppressed_after_cooldown_until_lift(self):
        p = m.PalmRejector(cooldown=0.4)
        p.feed_pen_event(m.EV_KEY, PEN, 1, 10.0)
        self.assertEqual(p.filter_contacts(TOUCH, 10.05), {})
        p.feed_pen_event(m.EV_KEY, PEN, 0, 10.1)
        # Cooldown expires at 10.5, but palm is still resting on screen:
        self.assertEqual(p.filter_contacts(TOUCH, 11.0), {})
        self.assertEqual(p.filter_contacts(TOUCH, 15.0), {})
        # Palm lifts:
        self.assertEqual(p.filter_contacts({}, 15.1), {})
        # Next finger tap works immediately:
        self.assertEqual(p.filter_contacts(TOUCH, 15.2), TOUCH)

    def test_first_finger_tap_works_after_pen_without_palm(self):
        p = m.PalmRejector(cooldown=0.4)
        p.feed_pen_event(m.EV_KEY, PEN, 1, 10.0)
        p.feed_pen_event(m.EV_KEY, PEN, 0, 10.1)
        # No palm touched the screen at all; after cooldown, first finger tap works:
        self.assertEqual(p.filter_contacts(TOUCH, 10.6), TOUCH)

    def test_eraser_tool_also_suppresses_touch(self):
        p = m.PalmRejector(cooldown=0.4)
        self.assertTrue(p.feed_pen_event(m.EV_KEY, RUB, 1, 10.0))
        self.assertEqual(p.filter_contacts(TOUCH, 10.1), {})
        p.feed_pen_event(m.EV_KEY, RUB, 0, 10.2)
        self.assertEqual(p.filter_contacts(TOUCH, 10.5), {})
        self.assertEqual(p.filter_contacts({}, 10.55), {})
        self.assertEqual(p.filter_contacts(TOUCH, 10.7), TOUCH)

    def test_ignores_unrelated_events(self):
        p = m.PalmRejector(cooldown=0.4)
        self.assertFalse(p.feed_pen_event(3, 0, 1000, 10.0))        # EV_ABS
        self.assertFalse(p.feed_pen_event(m.EV_KEY, 330, 1, 10.0))  # BTN_TOUCH
        self.assertEqual(p.filter_contacts(TOUCH, 10.01), TOUCH)


if __name__ == "__main__":
    unittest.main()
