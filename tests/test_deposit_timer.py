import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from demo import DepositTimer, fixture


class DepositMeasurement(unittest.TestCase):
    def test_requires_one_deposit_and_ordered_matching_recovery(self):
        timer = DepositTimer()
        f = fixture("bookkeeper-deposit")
        row = f["rows"][0]
        state = dict(rows=[row, row], runId=timer.correlation, events=[])
        timer.accept(state)
        self.assertIsNone(timer.start)
        state["rows"].pop()
        with patch("demo.time.monotonic_ns", side_effect=[1, 2, 3, 4]):
            timer.accept(state)
            timer.accept(state)
            timer.finish(state, True)
            self.assertIsNone(timer.duration)
            for kind in ("handoff-required", "operator-handback"):
                state["events"].append(dict(app="mock-bank", runId=timer.correlation,
                                            account=row["account"], kind=kind))
            timer.finish(state, False)
            self.assertIsNone(timer.duration)
            timer.finish(state, True)
            self.assertEqual(timer.duration, 3)
