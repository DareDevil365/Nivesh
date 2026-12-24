import unittest

import numpy as np
import pandas as pd

from services.nse_prices import merge

DAYS = pd.to_datetime(["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"])


def run(yahoo, nse):
    close = pd.DataFrame({"A": yahoo}, index=DAYS, dtype="float32")
    files = {d: pd.DataFrame({"close": [p], "volume": [7.0]}, index=["A"]) for d, p in zip(DAYS, nse)}
    return merge(close, close * 0 + 1, files)


class MergeTests(unittest.TestCase):
    def test_gap_is_filled_and_yahoo_is_kept(self):
        result = run([100, 101, np.nan, 103], [100, 101, 102, 103])
        self.assertEqual(list(result["close"]["A"]), [100, 101, 102, 103])
        self.assertEqual(result["volume"]["A"].iloc[2], 7)
        self.assertEqual((result["check"]["filled"], result["check"]["differ"]), (1, 0))

    def test_filled_price_follows_yahoos_adjusted_scale(self):
        self.assertEqual(run([50, 51, np.nan, 52], [100, 102, 103, 104])["close"]["A"].iloc[2], 51.5)

    def test_gap_beside_a_split_is_left_empty(self):
        # Yahoo halves the days before the split; the scale differs on each side of the gap
        self.assertTrue(np.isnan(run([50, 51, np.nan, 52], [100, 102, 51.5, 52])["close"]["A"].iloc[2]))
        self.assertTrue(np.isnan(run([100, 101, 102, np.nan], [100, 101, 102, 51])["close"]["A"].iloc[3]))

    def test_single_wrong_price_is_counted(self):
        self.assertEqual(run([100, 101, 150, 103], [100, 101, 102, 103])["check"]["differ"], 1)


if __name__ == "__main__":
    unittest.main()
