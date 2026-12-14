"""Deterministic ledger/snapshot fixtures. No box or external service is started."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
import math
from threading import Barrier
import unittest

from admission import ACTIVE, BOOT, VIDEO, Cost, Denied, Ledger, Reading, _CONFIG

LARGE = Cost(10000, 50000, 5000, 1000, 200, 100)
R = Reading(10, LARGE, {})


def ledger(**kwargs):
    return Ledger(replace(LARGE, **kwargs), clock=lambda: 10)


def race(count, fn):
    barrier = Barrier(count)
    def worker(i):
        barrier.wait(timeout=5)
        try:
            return fn(i)
        except Denied as e:
            return e
    with ThreadPoolExecutor(count) as pool:
        return list(pool.map(worker, range(count)))


class TestAdmission(unittest.TestCase):
    def test_pinned_weights(self):
        self.assertEqual(len(_CONFIG["measurements"]), 8)
        self.assertEqual(_CONFIG["source_sha256"], "034c3a2e4a6dbd7ff04a38376ea9f5baf73fb9ca1d0e794aaea503f096999c8a")
        self.assertEqual(BOOT, Cost(84, 1198, 0, 6, 1, 0))
        self.assertEqual(ACTIVE, Cost(84, 48, 0, 6, 1, 0))
        self.assertEqual(VIDEO, Cost(44, 314, 0, 2, 0, 1))

    def test_all_dimensions_deny_without_partial_charge(self):
        for d, minimum in asdict(replace(BOOT, disk_mib=16)).items():
            if minimum:
                with self.subTest(d=d):
                    a = ledger(**{d: minimum - 1})
                    with self.assertRaisesRegex(Denied, "POLICY:"+d):
                        a.begin("a", 1, R, disk_mib=16)
                    self.assertEqual(a.inspect(R)["reserved"], asdict(Cost()))

    def test_hard_and_unknown_policy(self):
        a = ledger()
        for bad in ({"hard": True}, {"gpu": True}, {"profile": "desktop"}):
            with self.assertRaises(Denied):
                a.begin("a", 1, R, disk_mib=1, **bad)
        with self.assertRaisesRegex(Denied,"UNKNOWN:mcpu"):
            a.begin("a", 1, replace(R, unavailable=("mcpu",)), disk_mib=1)
        self.assertFalse(a.inspect(R)["hard_quota"])
        self.assertEqual(a.inspect(R)["gpu"],"UNKNOWN")

    def test_full_boot_debit_only_until_ready(self):
        a = ledger(mcpu=BOOT.mcpu+ACTIVE.mcpu)
        one = a.begin("a", 1, R, disk_mib=16)
        with self.assertRaisesRegex(Denied, "POLICY:mcpu"):
            a.begin("b", 1, R, disk_mib=16)
        with self.assertRaisesRegex(Denied, "NOT_RECORDABLE"):
            a.start_video(one, R, disk_mib=1)
        a.ready(one)
        a.begin("b", 1, R, disk_mib=16)
        self.assertEqual(a.inspect(R)["charged"]["mcpu"], BOOT.mcpu + ACTIVE.mcpu)

    def test_observed_debit_not_double_charged(self):
        a = ledger(mib=168)
        t = a.begin("a", 1, R, disk_mib=1)
        fresh = replace(R, free=replace(LARGE, mib=100), observed={t.token:Cost(mib=68)})
        a.begin("b", 1, fresh, disk_mib=1)
        self.assertEqual(a.inspect(fresh)["charged"]["mib"], 168)
        self.assertEqual(a.inspect(fresh)["outstanding"]["mib"], 100)

    def test_overrun_and_pressure_recover(self):
        a = ledger(mib=168)
        t = a.begin("a", 1, R, disk_mib=1)
        over = replace(R, observed={t.token: Cost(mib=130)})
        with self.assertRaisesRegex(Denied, "POLICY:mib"):
            a.begin("b", 1, over, disk_mib=1)
        with self.assertRaisesRegex(Denied,"PRESSURE:mib"):
            a.begin("b", 1, replace(R, free=replace(LARGE, mib=167)), disk_mib=1)
        with self.assertRaisesRegex(Denied, "PRESSURE"):
            a.begin("b", 1, replace(R, pressure=True), disk_mib=1)
        a.begin("b", 1, R, disk_mib=1)

    def test_stale_unknown_nonfinite(self):
        a = Ledger(LARGE, age_ms=1, clock=lambda: 2_000_000)
        for t in [2_000_001, 0, math.nan]:
            with self.assertRaisesRegex(Denied, "STALE"):
                a.begin("a", 1, replace(R, at_ns=t), disk_mib=1)
        a.inspect(replace(R, at_ns=2_000_000))
        with self.assertRaisesRegex(Denied, "STALE"):
            a.inspect(replace(R, at_ns=1_999_999))
        with self.assertRaisesRegex(Denied, "UNMATCHED"):
            a.inspect(replace(R, at_ns=2_000_000, observed={"old": Cost()}))
        for x in [-1, 0.1, True, math.nan, math.inf]:
            with self.assertRaises(ValueError):
                Cost(mib=x)

    def test_cleanup_fences(self):
        a = ledger()
        old = a.begin("a", 1, R, disk_mib=2)
        with self.assertRaisesRegex(Denied,"BOX_BUSY"):
            a.begin("a", 2, R, disk_mib=2)
        with self.assertRaisesRegex(Denied, "CLEANUP_PENDING"):
            a.retire(old, scope_empty=False)
        self.assertEqual(a.inspect(R)["cleanup_pending"],1)
        with self.assertRaises(Denied):
            a.ready(old)
        self.assertTrue(a.retire(old, scope_empty=True))
        with self.assertRaisesRegex(Denied, "STALE_GENERATION"):
            a.begin("a", 1, R, disk_mib=2)
        a.begin("a", 2, R, disk_mib=2)
        self.assertFalse(a.retire(old, scope_empty=True))
        self.assertEqual(a.inspect(R)["active_entries"],1)
        with self.assertRaisesRegex(Denied,"STALE_LAUNCH"):
            a.ready(old)

    def test_video_finalize_preserves_disk(self):
        a = ledger(disk_mib=16)
        t = a.ready(a.begin("a", 1, R, disk_mib=4))
        rec = a.start_video(t, R, disk_mib=10)
        a.finish_video(rec, finalized=False)
        self.assertEqual(a.inspect(R)["recording_pending"], 1)
        self.assertEqual(a.inspect(R)["reserved"]["encoders"], 1)
        a.finish_video(rec, finalized=True)
        self.assertEqual(a.inspect(R)["reserved"]["disk_mib"],14)
        with self.assertRaisesRegex(Denied,"POLICY:disk_mib"):
            a.start_video(t, R, disk_mib=3)
        with self.assertRaisesRegex(Denied,"UNCALIBRATED_FPS"):
            a.start_video(t, R, disk_mib=1, fps=60)
        rec2 = a.start_video(t, R, disk_mib=2)
        with self.assertRaisesRegex(Denied,"STALE_RECORDER"):
            a.finish_video(rec, finalized=True)
        with self.assertRaisesRegex(Denied,"CLEANUP_PENDING"):
            a.retire(t, scope_empty=True)
        a.finish_video(rec2, finalized=True)
        a.retire(t, scope_empty=True)
        self.assertEqual(a.inspect(R)["reserved"], asdict(Cost()))

    def test_race_launch_and_repeat_release(self):
        a = ledger(mcpu=3*BOOT.mcpu)
        attempts = race(12, lambda i: a.begin(str(i), 1, R, disk_mib=1))
        winners = [x for x in attempts if not isinstance(x, Denied)]
        self.assertEqual(len(winners),3)
        self.assertEqual(a.inspect(R)["reserved"]["mcpu"],3*BOOT.mcpu)
        responses = race(6, lambda _: a.retire(winners[0], scope_empty=True))
        self.assertEqual(responses.count(True), 1)
        self.assertEqual(a.inspect(R)["active_entries"],2)

    def test_race_video(self):
        a = ledger(encoders=2)
        active = [a.ready(a.begin(str(i), 1, R, disk_mib=1)) for i in range(8)]
        attempts = race(8, lambda i: a.start_video(active[i], R, disk_mib=1))
        self.assertEqual(sum(not isinstance(r,Denied) for r in attempts), 2)
        self.assertEqual(a.inspect(R)["reserved"]["encoders"],2)
        self.assertEqual(a.inspect(R)["reserved"]["disk_mib"],10)

    def test_no_magic_box_limit(self):
        for n in (1, 2, 3, 4, 26):
            a = ledger(mib=n*BOOT.mib)
            for i in range(n):
                a.ready(a.begin(str(i), 1, R, disk_mib=3))
            with self.assertRaisesRegex(Denied, "POLICY:mib"):
                a.begin("next", 1, R, disk_mib=3)
            self.assertEqual(a.inspect(R)["active_entries"],n)
