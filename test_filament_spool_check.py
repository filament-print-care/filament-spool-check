from decimal import Decimal
from pathlib import Path
import unittest

import filament_spool_check as fsc


class TestFilamentSpoolCheck(unittest.TestCase):
    def test_exact_whole_copies_and_leftover(self) -> None:
        res = fsc.estimate_whole_copies(
            gross_g=Decimal("430"),
            tare_g=Decimal("180"),
            per_print_g=Decimal("50"),
            reserve_g=Decimal("0"),
        )
        self.assertEqual(res.net_remaining_g, Decimal("250"))
        self.assertEqual(res.usable_g, Decimal("250"))
        self.assertEqual(res.whole_copies, 5)
        self.assertEqual(res.leftover_after_copies_g, Decimal("0"))
        self.assertTrue(res.tight_margin_warning)

    def test_thin_tare_margin_warning(self) -> None:
        # 246 g roll minus 180 g tare = 66 g left for a 64 g print -> 2 g margin triggers caution.
        res = fsc.estimate_whole_copies(
            gross_g=Decimal("246"),
            tare_g=Decimal("180"),
            per_print_g=Decimal("64"),
        )
        self.assertEqual(res.whole_copies, 1)
        self.assertEqual(res.leftover_after_copies_g, Decimal("2"))
        self.assertTrue(res.tight_margin_warning)

    def test_comfortable_margin_clears_warning(self) -> None:
        res = fsc.estimate_whole_copies(
            gross_g=Decimal("320"),
            tare_g=Decimal("180"),
            per_print_g=Decimal("50"),
            reserve_g=Decimal("10"),
        )
        self.assertEqual(res.usable_g, Decimal("130"))
        self.assertEqual(res.whole_copies, 2)
        self.assertEqual(res.leftover_after_copies_g, Decimal("30"))
        self.assertFalse(res.tight_margin_warning)

    def test_negative_usable_returns_zero_copies(self) -> None:
        res = fsc.estimate_whole_copies(
            gross_g=Decimal("175"),
            tare_g=Decimal("180"),
            per_print_g=Decimal("40"),
        )
        self.assertEqual(res.whole_copies, 0)
        self.assertTrue(res.tight_margin_warning)

    def test_multicolor_shortage_not_hidden_by_plate_total(self) -> None:
        # Combined usable = 82 g, combined required = 64 g, yet White is 4 g short.
        rows = [
            {"color": "Blue", "gross_g": "250", "tare_g": "180", "reserve_g": "0", "required_g": "48"},
            {"color": "White", "gross_g": "192", "tare_g": "180", "reserve_g": "0", "required_g": "16"},
        ]
        results = fsc.check_multicolor_rows(rows)
        self.assertTrue(results[0].fits)
        self.assertEqual(results[0].margin_g, Decimal("22"))
        self.assertFalse(results[1].fits)
        self.assertEqual(results[1].margin_g, Decimal("-4"))

    def test_meters_to_grams_from_manufacturer_roll_spec(self) -> None:
        grams = fsc.meters_to_grams(
            full_roll_net_g=Decimal("1000"),
            full_roll_length_m=Decimal("330"),
            estimated_m=Decimal("33"),
        )
        self.assertEqual(grams, Decimal("100.00"))

    def test_cli_multicolor_example_exits_2_on_shortage(self) -> None:
        csv_path = Path(__file__).parent / "examples" / "spools.csv"
        exit_code = fsc.main(["multicolor", "--csv", str(csv_path), "--json"])
        self.assertEqual(exit_code, 2)


if __name__ == "__main__":
    unittest.main()
