"""Unit tests for FreshMart business logic."""

import unittest

from app.services import DomainError, compute_sale_totals, get_loyalty_tier


class TestSaleCalculations(unittest.TestCase):
    """Verify POS pricing, VAT, and loyalty point calculations."""

    def test_compute_sale_totals_with_default_vat(self):
        items = [
            {"quantity": 2, "unit_price": 1500},
            {"quantity": 1, "unit_price": 5000},
        ]
        result = compute_sale_totals(items)
        self.assertEqual(result["subtotal"], 8000)
        self.assertEqual(result["vat_amount"], 1440)
        self.assertEqual(result["total_amount"], 9440)
        self.assertEqual(result["points_earned"], 9)

    def test_compute_sale_totals_rejects_empty_basket(self):
        with self.assertRaises(DomainError):
            compute_sale_totals([])

    def test_compute_sale_totals_rejects_non_positive_quantity(self):
        with self.assertRaises(DomainError):
            compute_sale_totals([{"quantity": 0, "unit_price": 1000}])

    def test_compute_sale_totals_rejects_negative_price(self):
        with self.assertRaises(DomainError):
            compute_sale_totals([{"quantity": 1, "unit_price": -50}])


class TestLoyaltyTiers(unittest.TestCase):
    """Verify loyalty tier classification."""

    def test_loyalty_tiers(self):
        self.assertEqual(get_loyalty_tier(0), "Bronze")
        self.assertEqual(get_loyalty_tier(149), "Bronze")
        self.assertEqual(get_loyalty_tier(150), "Silver")
        self.assertEqual(get_loyalty_tier(499), "Silver")
        self.assertEqual(get_loyalty_tier(500), "Gold")


if __name__ == "__main__":
    unittest.main()
