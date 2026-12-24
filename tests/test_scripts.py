"""运行：python -m unittest discover -s tests"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import calc  # noqa: E402
import card  # noqa: E402
import validate_skill  # noqa: E402


class CalcTest(unittest.TestCase):
    def test_kelly_matches_numeric_optimum(self):
        for p, win, loss in [(0.7, 0.3, 0.6), (0.6, 1.0, 1.0), (0.3, 5.0, 1.0)]:
            grid = [i / 10000 for i in range(int(9999 / loss))]
            best = max(grid, key=lambda f: calc.growth(p, win, loss, f))
            self.assertAlmostEqual(calc.kelly(p, win, loss), best, places=3)

    def test_kelly_with_risk_free_rate(self):
        p, win, loss, r = 0.7, 0.3, 0.6, 0.015
        def g(f):
            return p * math.log(1 + r + f * (win - r)) + (1 - p) * math.log(1 + r - f * (loss + r))
        best = max((i / 10000 for i in range(9000)), key=g)
        self.assertAlmostEqual(calc.kelly(p, win, loss, r), best, places=3)
        self.assertEqual(calc.kelly(p, 0.01, loss, r), 0)

    def test_positive_ev_can_still_shrink(self):
        self.assertGreater(calc.edge(0.7, 0.3, 0.6), 0)
        self.assertLess(calc.growth(0.7, 0.3, 0.6, 0.5), 0)

    def test_no_edge_no_bet(self):
        self.assertEqual(calc.kelly(0.6, 0.3, 0.6), 0)
        self.assertAlmostEqual(calc.breakeven(0.3, 0.6), 2 / 3)

    def test_total_loss_is_ruin(self):
        self.assertEqual(calc.growth(0.9, 1, 1, 1), -math.inf)

    def test_rare_event_posterior(self):
        self.assertAlmostEqual(calc.posterior(0.01, 0.9, 0.05), 0.1538, places=4)

    def test_evpi(self):
        best, value, cap = calc.evpi([0.4, 0.6], {"做": [100, -50], "不做": [0, 0]})
        self.assertEqual((best, round(value, 6), round(cap, 6)), ("做", 10, 30))

    def test_ruin_direction(self):
        big, _ = calc.ruin(0.7, 0.3, 0.6, 0.5, 20, 0.5, trials=3000)
        small, _ = calc.ruin(0.7, 0.3, 0.6, 0.08, 20, 0.5, trials=3000)
        self.assertGreater(big, small)

    def test_brier(self):
        self.assertAlmostEqual(calc.brier([(0.5, 1), (0.5, 0)]), 0.25)

    def test_sample_size(self):
        # 教科书例：50% 对 60%，80% 功效，约每组 385 人
        self.assertAlmostEqual(calc.sample_size(0.5, 0.1), 385, delta=3)
        self.assertGreater(calc.sample_size(0.4, 0.015), 16000)
        with self.assertRaises(ValueError):
            calc.sample_size(0.4, 0)

    def test_bad_input_is_reported(self):
        self.assertEqual(calc.main(["evpi", "--probs", "0.4,0.4", "--option", "a=1,2"]), 2)


class CardTest(unittest.TestCase):
    def setUp(self):
        self.cards = card.load()

    def test_pick_by_id_and_name(self):
        self.assertEqual(card.pick(self.cards, "3.6"), ["3.6"])
        self.assertEqual(card.pick(self.cards, "凯利公式"), ["3.6"])
        self.assertEqual(card.pick(self.cards, "不存在的工具"), [])

    def test_exact_name_beats_substring(self):
        self.assertEqual(card.pick(self.cards, "平台"), ["5.9"])

    def test_playbooks_match_skill_list(self):
        for i in range(1, 12):
            self.assertIsNotNone(card.playbook(str(i)))
        self.assertIsNone(card.playbook("12"))

    def test_find_ranks_triggers_first(self):
        self.assertIn("8.6", card.find(self.cards, "沉没成本")[:3])


class CatalogTest(unittest.TestCase):
    def test_catalog_is_valid(self):
        self.assertEqual(validate_skill.run(), [])


if __name__ == "__main__":
    unittest.main()
