"""Unit tests that do not need MATLAB (CI runs these)."""
import unittest

from aibridge import analysis


class TheoryTest(unittest.TestCase):
    def test_continuous_branch(self):
        for alpha, expected in ((0, 514.8), (30, 445.83), (60, 257.4)):
            got = analysis.theory_ud(alpha)["theoryUd"]
            self.assertAlmostEqual(got, expected, places=1, msg="alpha=%s" % alpha)

    def test_discontinuous_branch(self):
        # resistive load: the formula switches above 60 deg
        self.assertEqual(analysis.theory_ud(90)["mode"], "discontinuous")
        self.assertAlmostEqual(analysis.theory_ud(90)["theoryUd"], 68.97, places=1)
        self.assertAlmostEqual(analysis.theory_ud(120)["theoryUd"], 0.0, places=3)

    def test_branches_meet_at_60(self):
        self.assertAlmostEqual(analysis.theory_ud(60)["theoryUd"],
                               analysis.theory_ud(60.0001)["theoryUd"], places=1)

    def test_blocked_beyond_120(self):
        self.assertEqual(analysis.theory_ud(150)["mode"], "blocked")
        self.assertEqual(analysis.theory_ud(150)["theoryUd"], 0.0)

    def test_u2_override(self):
        self.assertAlmostEqual(analysis.theory_ud(0, u2=110)["theoryUd"], 257.4, places=1)


class CompareRowsTest(unittest.TestCase):
    def make_run(self, alpha, mean_ud):
        return {"alpha": alpha, "meanUd": mean_ud, "meanId": mean_ud / 20.0,
                "peakId": mean_ud / 15.0, "rippleUd": 269.9, "conductionRatio": 1.0,
                "runId": "r1", "csv": "x.csv"}

    def test_error_percentage(self):
        rows = analysis.compare_rows([self.make_run(30, 443.13)])
        self.assertEqual(rows[0]["alphaDeg"], 30)
        self.assertAlmostEqual(rows[0]["errorPct"], -0.61, places=1)

    def test_zero_theory_does_not_divide_by_zero(self):
        rows = analysis.compare_rows([self.make_run(150, 0.0)])
        self.assertIsNone(rows[0]["errorPct"])


if __name__ == "__main__":
    unittest.main()
