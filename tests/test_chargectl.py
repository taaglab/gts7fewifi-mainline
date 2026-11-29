# SPDX-License-Identifier: GPL-2.0-only
import importlib.machinery, importlib.util, pathlib, unittest
from unittest import mock
_l = importlib.machinery.SourceFileLoader("c", str(pathlib.Path(__file__).with_name("gts7fe-chargectl")))
c = importlib.util.module_from_spec(importlib.util.spec_from_loader("c", _l)); _l.exec_module(c)

CAPS = [int.from_bytes(bytes.fromhex(h), "little")
        for h in ("2c91010a", "2cd10200", "2cc10300", "2cb10400", "45410600")]


class IO:
    def __init__(self):
        self.sent = []

    def send(self, h, o):
        self.sent.append((h, o))


def msg(t, n=0, i=0):
    return t | (2 << 6) | (1 << 8) | (i << 9) | (n << 12)


class Board:
    def __init__(self, **chg):
        self.pd = {c.CC_CNTL1: 0x45, c.PD_CNTL2: 0x04}
        self.chg = {c.CHG_STATUS1: 0, c.CHG_STATUS3: 0, c.CHG_CNTL2: 0x05, c.BSTCNTL1: 0x00}
        self.roles = []
        self.muic = {c.MUIC_CNTL: 0x24, c.MANUAL_SW: 0x00}
        self.otg = c.Otg(lambda r: self.pd.get(r, 0), self.pd.__setitem__,
                         self.chg.__getitem__, self.chg.__setitem__,
                         self.muic.__getitem__, self.muic.__setitem__, self.roles.append)

    def plug(self, soc=80, temp=25, cc=0x02):
        self.otg.step(cc, soc, temp)
        return self.otg.step(cc, soc, temp)

    @property
    def boosting(self):
        return self.chg[c.CHG_CNTL2] & 0x0F == c.MODE_OTG


class OtgTests(unittest.TestCase):
    def test_plug_and_unplug(self):
        b = Board()
        b.otg.step(0x02, 80, 25)
        self.assertFalse(b.boosting)                      # debounce
        b.otg.step(0x02, 80, 25)
        self.assertTrue(b.boosting)
        self.assertEqual((b.muic[c.MUIC_CNTL], b.muic[c.MANUAL_SW]), (0x26, 0x89))
        self.assertEqual((b.chg[c.BSTCNTL1], b.roles[-1], b.pd[c.PD_CNTL2]), (0x46, "host", 0x07))
        self.assertTrue(b.otg.step(0x00, 80, 25))
        self.assertFalse(b.boosting)
        self.assertEqual((b.roles[-1], b.pd[c.PD_CNTL2]), ("device", 0x04))
        self.assertEqual((b.muic[c.MUIC_CNTL], b.muic[c.MANUAL_SW]), (0x24, 0x00))
        self.assertFalse(b.otg.step(0x00, 80, 25))

    def test_charger_or_computer_never_boosts(self):
        b = Board()
        for cc in (0x01, 0x11, 0x03):
            b.plug(cc=cc)
        self.assertEqual((b.boosting, b.roles), (False, []))

    def test_never_boosts_into_external_vbus(self):
        b = Board()
        b.chg[c.CHG_STATUS1] = c.VBUS_OK
        b.plug()
        self.assertFalse(b.boosting)
        b.chg[c.CHG_STATUS1] = 0
        b.otg.step(0x02, 80, 25)
        self.assertTrue(b.boosting)

    def test_low_battery_heat_and_unknown_are_refused_until_unplug(self):
        for soc, temp in ((14, 25), (80, 50), (None, 25), (80, None)):
            b = Board()
            b.plug(soc, temp)
            if soc is not None:                           # unknown level: see below
                b.otg.step(0x02, 80, 25)
                self.assertFalse(b.boosting, (soc, temp))
            b.otg.step(0x00, 80, 25)
            b.plug()
            self.assertTrue(b.boosting)

    def test_stale_battery_level_after_sleep_keeps_boost_for_a_while(self):
        b = Board()
        with mock.patch.object(c.time, "monotonic", lambda: now[0]):
            now = [100.0]
            b.plug()
            for now[0] in (101.0, 101.0 + c.SOC_GRACE_S - 1):
                b.otg.step(0x02, None, 25)
                self.assertTrue(b.boosting)
            b.otg.step(0x02, 80, 25)                      # fresh again: clock restarts
            now[0] = 500.0
            b.otg.step(0x02, None, 25)
            self.assertTrue(b.boosting)
            now[0] = 500.0 + c.SOC_GRACE_S
            b.otg.step(0x02, None, 25)                    # missing too long
            self.assertFalse(b.boosting)
            b.otg.step(0x02, 80, 25)
            self.assertFalse(b.boosting)                  # latched until unplugged

    def test_plug_while_level_is_stale_waits_without_latching(self):
        b = Board()
        b.plug(soc=None)
        self.assertFalse(b.boosting)
        b.otg.step(0x02, 80, 25)
        self.assertTrue(b.boosting)

    def test_heat_and_low_level_still_act_at_once(self):
        for soc, temp in ((None, 50), (None, None), (14, 25)):
            b = Board()
            b.plug()
            b.otg.step(0x02, soc, temp)
            self.assertFalse(b.boosting, (soc, temp))

    def test_overcurrent_latches_off(self):
        b = Board()
        b.plug()
        b.chg[c.CHG_STATUS3] = c.OTG_FAULT
        b.otg.step(0x02, 80, 25)
        b.chg[c.CHG_STATUS3] = 0
        b.otg.step(0x02, 80, 25)
        self.assertEqual((b.boosting, b.roles[-1]), (False, "device"))

    def test_startup_clears_stale_boost_and_only_sets_drp_when_empty(self):
        b = Board()
        b.chg[c.CHG_CNTL2] = 0x07
        b.otg.start_port(0x01)
        self.assertEqual((b.boosting, b.pd[c.CC_CNTL1], b.roles), (False, 0x45, ["device"]))
        b.otg.step(0x00, 80, 25)                          # charger unplugged later
        self.assertEqual(b.pd[c.CC_CNTL1], c.CC_DRP)


class RoleTests(unittest.TestCase):
    def test_role_is_written_even_if_it_already_reads_that_way(self):
        opened = mock.mock_open(read_data="host\n")
        with mock.patch("builtins.open", opened):
            c.set_role("host")
        opened().write.assert_called_once_with("host")


class ChargeEnableTests(unittest.TestCase):
    def run_apply(self, **regs):
        chg = {c.CHG_CNTL1: 0x64, c.CHG_CNTL2: 0x05, c.VBUSCNTL: 0x54, c.CHGCNTL2: 0, c.CHGCNTL4: 0x67}
        chg.update({getattr(c, k): v for k, v in regs.items()})
        writes = []

        def write(_, __, reg, value):
            writes.append((reg, value))
            chg[reg] = value
        with mock.patch.object(c, "read", lambda _, __, r: bytes([chg[r]])), \
                mock.patch.object(c, "write", write):
            c.apply(None, 2220, 3200, 4380)
        return chg, writes

    def test_enables_at_low_input_then_raises(self):
        chg, writes = self.run_apply()
        self.assertEqual(chg[c.CHG_CNTL1], 0x6C)
        self.assertEqual(writes[:2], [(c.VBUSCNTL, c.vbus_code(500)), (c.CHG_CNTL1, 0x6C)])
        self.assertEqual(chg[c.VBUSCNTL], c.vbus_code(2220))

    def test_left_alone_when_set_or_boosting(self):
        for regs in ({"CHG_CNTL1": 0x6C}, {"CHG_CNTL2": 0x07}):
            _, writes = self.run_apply(**regs)
            self.assertNotIn(c.CHG_CNTL1, [r for r, _ in writes])


class Tests(unittest.TestCase):
    def test_offer_choice_never_above_9v(self):
        self.assertEqual(c.choose_offer(CAPS), (2, 9000, 3000))
        self.assertEqual(c.choose_offer([CAPS[0]] + CAPS[2:]), (1, 5000, 3000))
        self.assertIsNone(c.choose_offer(CAPS[2:]))

    def test_negotiation(self):
        io = IO(); s = c.Sink(io)
        s.handle(msg(1, 5, 0), CAPS)
        self.assertEqual(io.sent, [(0x1042, [c.request_object(2, 3000)])])
        self.assertIsNone(s.offer)
        s.handle(msg(3, 0, 1), []); s.handle(msg(6, 0, 2), [])
        self.assertEqual((s.state, s.offer), ("contract", (9000, 3000)))
        s.handle(msg(8, 0, 3), [])
        self.assertEqual(len(io.sent[-1][1]), 2)
        s.handle(msg(13, 0, 0), [])
        self.assertEqual((s.state, s.offer, io.sent[-1][0] & 0x1F), ("wait_caps", None, 3))

    def test_input_limits(self):
        self.assertEqual(c.input_limit(0x11, None, False, 1), 500)      # waiting for PD
        self.assertEqual(c.input_limit(0x11, None, False, 5), 3000)
        self.assertEqual(c.input_limit(0x09, None, False, 5), 1500)
        self.assertEqual(c.input_limit(0x21, None, False, 5), 500)      # computer port
        self.assertEqual(c.input_limit(0x00, (9000, 3000), False, 5), 500)
        self.assertEqual(c.input_limit(0x11, (9000, 2000), False, 0), 2000)
        self.assertEqual(c.input_limit(0x11, None, True, 5), 500)

    def test_thermal_bands(self):
        t = c.Thermal()
        self.assertEqual(t.limits(25, 3000), (3000, 3200, 4380))
        self.assertEqual(t.limits(42, 3000), (3000, 3200, 4150))
        self.assertEqual(t.limits(41, 3000), (3000, 3200, 4150))        # hysteresis
        self.assertEqual(t.limits(39.9, 3000), (3000, 3200, 4380))
        self.assertEqual(t.limits(50, 3000), (500, 110, 4150))
        self.assertEqual(t.limits(49, 3000), (500, 110, 4150))
        self.assertEqual(c.Thermal().limits(10, 3000)[1], 2700)
        self.assertEqual(c.Thermal().limits(2, 3000)[1], 900)
        self.assertEqual(c.Thermal().limits(-1, 3000)[:2], (500, 110))
        self.assertEqual(c.Thermal().limits(None, 3000), (500, 500, 4150))
        self.assertEqual(c.Thermal().limits(25, 500), (500, 500, 4380))

    def test_register_codes(self):
        self.assertEqual((c.vbus_code(500), c.chg_code(500)), (0x10, 0x20))
        self.assertEqual((c.vbus_code(1500), c.chg_code(1500)), (0x38, 0x60))
        self.assertEqual((c.vbus_code(3000), c.chg_code(3200)), (116, 204))
        self.assertEqual(c.float_code(4380), 0x67 & 0x3F)               # value on the chip
        self.assertEqual(c.float_code(4150), 16)


if __name__ == "__main__":
    unittest.main()
