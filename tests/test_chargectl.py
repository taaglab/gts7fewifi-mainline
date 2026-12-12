# SPDX-License-Identifier: GPL-2.0-only
import importlib.machinery, importlib.util, pathlib, unittest
from unittest import mock
_p = pathlib.Path(__file__).with_name("gts7fe-chargectl")
if not _p.exists():
    _p = pathlib.Path(__file__).resolve().parent.parent / "rootfs/usr/local/sbin/gts7fe-chargectl"
_l = importlib.machinery.SourceFileLoader("c", str(_p))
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


class MuicTests(unittest.TestCase):
    def test_muic_input_limit_and_name(self):
        self.assertEqual(c.muic_input_limit(c.DEV_TYPE1_DCP), 1800)
        self.assertEqual(c.muic_input_limit(c.DEV_TYPE1_U200), 1800)
        self.assertEqual(c.muic_input_limit(c.DEV_TYPE1_CDP), 1500)
        self.assertEqual(c.muic_input_limit(c.DEV_TYPE1_SDP), 500)
        self.assertEqual(c.muic_input_limit(c.DEV_TYPE1_DCD_OUT_SDP), 500)
        self.assertEqual(c.muic_input_limit(c.DEV_TYPE1_LO_TA | c.DEV_TYPE1_DCP), 500)
        self.assertEqual(c.muic_input_limit(0x00), 0)
        self.assertEqual(c.muic_charger_name(c.DEV_TYPE1_DCP), "dcp")
        self.assertEqual(c.muic_charger_name(c.DEV_TYPE1_DCP, "afc_9v"), "afc_9v")
        self.assertEqual(c.muic_charger_name(c.DEV_TYPE1_CDP), "cdp")
        self.assertEqual(c.muic_charger_name(c.DEV_TYPE1_SDP), "sdp")
        self.assertEqual(c.muic_charger_name(0x00), "none")

    def test_input_limit_with_muic(self):
        # Waiting for PD still stays at 500 mA
        self.assertEqual(c.input_limit(0x21, None, False, 1, 1800), 500)
        # After PD_WAIT_S on A-to-C (CC=0x21 default Rp), DCP gets 1800 mA
        self.assertEqual(c.input_limit(0x21, None, False, 5, 1800), 1800)
        # Computer port (SDP) stays 500 mA
        self.assertEqual(c.input_limit(0x21, None, False, 5, 500), 500)
        # Rp 3A (C-to-C) wins over MUIC DCP 1800 mA
        self.assertEqual(c.input_limit(0x11, None, False, 5, 1800), 3000)
        # PD offer wins over everything
        self.assertEqual(c.input_limit(0x21, (9000, 1650), False, 5, 1800), 1650)

    def test_choose_afc_rx_never_above_9v(self):
        # 5V 2A (0x08), 9V 1.65A (0x46), 12V 2.1A (0x79) -> must pick 9V 0x46
        self.assertEqual(c.choose_afc_rx([0x08, 0x46, 0x79, 0x00]), 0x46)
        # Only 12V offered -> None
        self.assertIsNone(c.choose_afc_rx([0x79, 0x00]))
        # Picks higher current at 9V
        self.assertEqual(c.choose_afc_rx([0x45, 0x46, 0x00]), 0x46)

    def _make_muic(self, vbus_seq=(90,), int2_seq=(), dev1=0x04, dev2=0x40):
        regs = {
            c.MUIC_INTMASK2: 0x00,
            c.MUIC_DEV_TYPE1: dev1,
            c.MUIC_DEV_TYPE2: dev2,
            c.MUIC_AFCCNTL: 0x00,
            c.MUIC_AFCTXD: 0x00,
            c.MUIC_AFCSTATUS: 0x00,
            c.MUIC_VBUS_VOLTAGE: 50,
            c.MUIC_REG_VBUS: 0x47,
        }
        int2_iter = iter(int2_seq)
        vbus_iter = iter(vbus_seq)
        writes = []

        def mr(reg):
            if reg == c.MUIC_INT2:
                if regs[c.MUIC_AFCCNTL] & c.AFCCTRL_VBUS_READ:
                    return c.INT2_VBUS_UPDATE
                return next(int2_iter, 0)
            if reg == c.MUIC_VBUS_VOLTAGE:
                return next(vbus_iter, vbus_seq[-1])
            return regs.get(reg, 0)

        def mw(reg, val):
            writes.append((reg, val))
            regs[reg] = val

        return regs, writes, c.MuicHv(mr, mw, sleep=lambda _: None)

    def test_afc_9v_accepted(self):
        regs, _, hv = self._make_muic(vbus_seq=(90,), int2_seq=(0, c.INT2_AFC_ACCEPTED))
        res = hv.negotiate(c.DEV_TYPE1_DCP, c.DEV_TYPE2_HVDCP)
        self.assertEqual(res, (9000, 1650, "afc_9v", 9000))
        self.assertEqual(hv.offer, (9000, 1650))
        self.assertEqual(regs[c.MUIC_AFCTXD], c.AFC_TXBYTE_9V_1_65A)
        self.assertEqual(regs[c.MUIC_AFCCNTL] & c.AFCCTRL_ENAFC, 0)

    def test_afc_multibyte_caps_at_9v(self):
        regs, _, hv = self._make_muic(vbus_seq=(90,), int2_seq=(0, c.INT2_MULTI_BYTE, c.INT2_AFC_ACCEPTED))
        regs[c.MUIC_AFC_RXD1] = 0x79        # 12 V (must be ignored)
        regs[c.MUIC_AFC_RXD1 + 1] = 0x46    # 9 V 1.65 A
        regs[c.MUIC_AFC_RXD1 + 2] = 0x00
        res = hv.negotiate(c.DEV_TYPE1_DCP, c.DEV_TYPE2_HVDCP)
        self.assertEqual(res, (9000, 1650, "afc_9v", 9000))
        self.assertEqual(regs[c.MUIC_AFCTXD], 0x46)

    def test_qc20_fallback_after_afc_errors(self):
        regs, _, hv = self._make_muic(
            vbus_seq=(90,),
            int2_seq=(0, c.INT2_AFC_ERROR, c.INT2_AFC_ERROR, c.INT2_AFC_ERROR),
            dev1=c.DEV_TYPE1_DCP | c.DEV_TYPE1_QC20_TA,
        )
        res = hv.negotiate(c.DEV_TYPE1_DCP, c.DEV_TYPE2_HVDCP)
        self.assertEqual(res, (9000, 1650, "qc20_9v", 9000))
        self.assertEqual(regs[c.MUIC_AFCCNTL] & 0xC0, c.AFCCTRL_QC20_9V)
        hv.reset()
        self.assertEqual(regs[c.MUIC_AFCCNTL] & 0xC0, 0)
        self.assertIsNone(hv.offer)
        self.assertFalse(hv.attempted)

    def test_hv_vbus_fails_returns_to_5v(self):
        regs, _, hv = self._make_muic(vbus_seq=(50,), int2_seq=(0, c.INT2_AFC_ERROR, c.INT2_AFC_ERROR, c.INT2_AFC_ERROR))
        res = hv.negotiate(c.DEV_TYPE1_DCP, c.DEV_TYPE2_HVDCP)
        self.assertIsNone(res)
        self.assertIsNone(hv.offer)
        self.assertEqual(regs[c.MUIC_AFCCNTL] & 0xC1, 0)

    def test_plain_dcp_or_sdp_never_writes_afc(self):
        for d1, d2 in ((c.DEV_TYPE1_DCP, 0x00), (c.DEV_TYPE1_SDP, 0x00), (c.DEV_TYPE1_LO_TA | c.DEV_TYPE1_DCP, c.DEV_TYPE2_HVDCP)):
            _, writes, hv = self._make_muic(dev1=d1, dev2=d2)
            self.assertIsNone(hv.negotiate(d1, d2))
            self.assertEqual(writes, [])


class PdRecoveryTests(unittest.TestCase):
    def test_choose_offer_highest_power_capped_at_9v(self):
        pdo = lambda mv, ma: ((mv // 50) << 10) | (ma // 10)
        # 5 V 3 A (15 W) vs 9 V 2.22 A (20 W) vs 15 V 3 A (ignored) -> 9 V 2.22 A
        self.assertEqual(c.choose_offer([pdo(5000, 3000), pdo(9000, 2220), pdo(15000, 3000)]),
                         (2, 9000, 2220))
        # 5 V 3 A (15 W) vs weak 9 V 1 A (9 W) -> 5 V 3 A
        self.assertEqual(c.choose_offer([pdo(5000, 3000), pdo(9000, 1000)]),
                         (1, 5000, 3000))
        # Equal power (5 V 3 A = 15 W vs 9 V 1.67 A = 15.03 W) -> 9 V
        self.assertEqual(c.choose_offer([pdo(5000, 3000), pdo(9000, 1670)]),
                         (2, 9000, 1670))

    def test_pd_stalled_timeouts_and_tx_err(self):
        self.assertFalse(c.pd_stalled("wait_caps", 10.0, tx_err=True))
        self.assertFalse(c.pd_stalled("contract", 10.0, tx_err=True))
        self.assertFalse(c.pd_stalled("wait_accept", 0.5, tx_err=False))
        self.assertTrue(c.pd_stalled("wait_accept", 0.01, tx_err=True))
        self.assertTrue(c.pd_stalled("wait_accept", c.PD_ACCEPT_TIMEOUT_S, tx_err=False))
        self.assertFalse(c.pd_stalled("wait_ps_rdy", 0.5, tx_err=True))
        self.assertTrue(c.pd_stalled("wait_ps_rdy", c.PD_PS_RDY_TIMEOUT_S, tx_err=False))

    def test_after_hard_reset_flushes_rx_and_reenables_pd(self):
        writes = []

        class FakePort(c.Port):
            def __init__(self):
                pass

            def w(self, reg, *data):
                writes.append((reg, data))

        FakePort().after_hard_reset()
        self.assertEqual(writes, [
            (c.PD_CNTL4, (0x01,)),
            (c.RX_BUF_ST, (0x10,)),
            (c.PD_CNTL1, (0x08,)),
        ])


if __name__ == "__main__":
    unittest.main()
