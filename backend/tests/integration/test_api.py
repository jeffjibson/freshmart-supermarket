"""Integration tests for FreshMart REST API, authentication, RBAC, and database workflows."""

import os
import unittest

from app import create_app


class TestFreshMartApiIntegration(unittest.TestCase):
    """End-to-end API integration tests against configured database."""

    def setUp(self):
        db_url = os.environ.get("TEST_DATABASE_URL", "sqlite:///:memory:")
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_URL": db_url,
                "SEED_DATA": True,
            }
        )
        self.client = self.app.test_client()
        self.admin_headers = self._auth_headers("admin", "admin123")

    def tearDown(self):
        self.app.extensions["freshmart_db"].close()

    def _auth_headers(self, username: str, password: str) -> dict[str, str]:
        resp = self.client.post("/api/auth/login", json={"username": username, "password": password})
        self.assertEqual(resp.status_code, 200)
        token = resp.get_json()["token"]
        return {"Authorization": f"Bearer {token}"}

    def test_health_and_readiness_probes(self):
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["status"], "healthy")

        ready = self.client.get("/ready")
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.get_json()["status"], "ready")

    def test_authentication_required_and_invalid_login_rejected(self):
        unauth = self.client.get("/api/products")
        self.assertEqual(unauth.status_code, 401)

        bad_login = self.client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
        self.assertEqual(bad_login.status_code, 401)

    def test_three_users_login_and_rbac_permissions(self):
        # Admin can view users and daily reports
        users_resp = self.client.get("/api/users", headers=self.admin_headers)
        self.assertEqual(users_resp.status_code, 200)
        usernames = {u["username"] for u in users_resp.get_json()["users"]}
        self.assertEqual(usernames, {"admin", "cashier", "inventory"})

        # Cashier can access POS/customers but not inventory mutations or admin reports
        cashier_headers = self._auth_headers("cashier", "cashier123")
        self.assertEqual(self.client.get("/api/customers", headers=cashier_headers).status_code, 200)
        self.assertEqual(
            self.client.patch("/api/products/1/stock", json={"delta": 5}, headers=cashier_headers).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/reports/daily-sales", headers=cashier_headers).status_code, 403)

        # Inventory manager can adjust stock & view orders, but cannot process POS sales or admin reports
        inv_headers = self._auth_headers("inventory", "inventory123")
        self.assertEqual(
            self.client.patch("/api/products/1/stock", json={"delta": 5}, headers=inv_headers).status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/purchase-orders", headers=inv_headers).status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/sales",
                json={"branch_id": 1, "items": [{"product_id": 1, "quantity": 1}]},
                headers=inv_headers,
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/reports/daily-sales", headers=inv_headers).status_code, 403)

        # Logout revokes the token
        logout_resp = self.client.post("/api/auth/logout", headers=cashier_headers)
        self.assertEqual(logout_resp.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me", headers=cashier_headers).status_code, 401)

    def test_three_kigali_branches_seeded(self):
        resp = self.client.get("/api/branches", headers=self.admin_headers)
        self.assertEqual(resp.status_code, 200)
        branches = resp.get_json()["branches"]
        self.assertGreaterEqual(len(branches), 3)
        names = {b["name"] for b in branches}
        self.assertTrue({"Kigali Heights", "Nyabugogo", "Remera"}.issubset(names))

    def test_pos_checkout_updates_inventory_loyalty_and_daily_report(self):
        cashier_headers = self._auth_headers("cashier", "cashier123")
        products_resp = self.client.get("/api/products", headers=cashier_headers)
        product = products_resp.get_json()["products"][0]
        initial_stock = product["stock_quantity"]

        cust_resp = self.client.get("/api/customers", headers=cashier_headers)
        customer = cust_resp.get_json()["customers"][0]
        initial_points = customer["loyalty_points"]

        sale_resp = self.client.post(
            "/api/sales",
            headers=cashier_headers,
            json={
                "branch_id": product["branch_id"],
                "customer_id": customer["id"],
                "items": [{"product_id": product["id"], "quantity": 2}],
            },
        )
        self.assertEqual(sale_resp.status_code, 201)
        sale = sale_resp.get_json()["sale"]
        self.assertGreater(sale["total_amount"], 0)
        self.assertGreater(sale["points_earned"], 0)

        updated_products = self.client.get("/api/products", headers=cashier_headers).get_json()["products"]
        updated_product = next(p for p in updated_products if p["id"] == product["id"])
        self.assertEqual(updated_product["stock_quantity"], initial_stock - 2)

        updated_customers = self.client.get("/api/customers", headers=cashier_headers).get_json()["customers"]
        updated_customer = next(c for c in updated_customers if c["id"] == customer["id"])
        self.assertEqual(updated_customer["loyalty_points"], initial_points + sale["points_earned"])

        report_resp = self.client.get("/api/reports/daily-sales", headers=self.admin_headers)
        self.assertEqual(report_resp.status_code, 200)
        report = report_resp.get_json()
        self.assertGreaterEqual(report["summary"]["transaction_count"], 1)
        self.assertGreaterEqual(report["summary"]["total_revenue"], sale["total_amount"])

    def test_pos_checkout_blocks_overselling(self):
        product = self.client.get("/api/products", headers=self.admin_headers).get_json()["products"][0]
        resp = self.client.post(
            "/api/sales",
            headers=self.admin_headers,
            json={
                "branch_id": product["branch_id"],
                "items": [{"product_id": product["id"], "quantity": product["stock_quantity"] + 500}],
            },
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Insufficient stock", resp.get_json()["error"])

    def test_supplier_purchase_order_and_receive_replenishes_stock(self):
        inv_headers = self._auth_headers("inventory", "inventory123")
        product = self.client.get("/api/products", headers=inv_headers).get_json()["products"][0]
        supplier = self.client.get("/api/suppliers", headers=inv_headers).get_json()["suppliers"][0]
        initial_stock = product["stock_quantity"]

        create_resp = self.client.post(
            "/api/purchase-orders",
            headers=inv_headers,
            json={
                "supplier_id": supplier["id"],
                "product_id": product["id"],
                "branch_id": product["branch_id"],
                "quantity": 15,
                "unit_cost": 1100,
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        order_id = create_resp.get_json()["purchase_order"]["id"]

        receive_resp = self.client.post(f"/api/purchase-orders/{order_id}/receive", headers=inv_headers)
        self.assertEqual(receive_resp.status_code, 200)
        self.assertEqual(receive_resp.get_json()["purchase_order"]["status"], "RECEIVED")

        updated_products = self.client.get("/api/products", headers=inv_headers).get_json()["products"]
        updated_product = next(p for p in updated_products if p["id"] == product["id"])
        self.assertEqual(updated_product["stock_quantity"], initial_stock + 15)


if __name__ == "__main__":
    unittest.main()
