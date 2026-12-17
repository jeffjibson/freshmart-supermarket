"""Business logic services for POS, inventory, loyalty, suppliers, and reporting."""

from typing import Any, Optional

from .db import Database


class DomainError(ValueError):
    """Raised when a business rule or validation fails."""


def compute_sale_totals(
    line_items: list[dict[str, int]],
    vat_rate: float = 0.18,
    loyalty_rate_rwf: int = 1000,
) -> dict[str, int]:
    """Calculate subtotal, VAT, total amount, and loyalty points for a POS basket."""
    if not line_items:
        raise DomainError("Sale must include at least one item.")

    subtotal = 0
    for item in line_items:
        qty = item["quantity"]
        price = item["unit_price"]
        if qty <= 0:
            raise DomainError("Item quantity must be greater than zero.")
        if price < 0:
            raise DomainError("Item unit price cannot be negative.")
        subtotal += qty * price

    vat_amount = round(subtotal * vat_rate)
    total_amount = subtotal + vat_amount
    points_earned = total_amount // loyalty_rate_rwf if loyalty_rate_rwf > 0 else 0
    return {
        "subtotal": subtotal,
        "vat_amount": vat_amount,
        "total_amount": total_amount,
        "points_earned": points_earned,
    }


def get_loyalty_tier(points: int) -> str:
    """Return customer loyalty tier based on accumulated points."""
    if points >= 500:
        return "Gold"
    if points >= 150:
        return "Silver"
    return "Bronze"


def process_pos_sale(
    db: Database,
    branch_id: int,
    items: list[dict[str, Any]],
    customer_id: Optional[int] = None,
    vat_rate: float = 0.18,
    loyalty_rate_rwf: int = 1000,
) -> dict[str, Any]:
    """Atomically validate stock, record a POS sale, update inventory, and award loyalty points."""
    if not items:
        raise DomainError("At least one item is required for checkout.")

    with db.connection() as conn:
        branch = db.fetch_one(conn, "SELECT id, name FROM branches WHERE id = ?", (branch_id,))
        if not branch:
            raise DomainError(f"Branch {branch_id} does not exist.")

        if customer_id is not None:
            customer = db.fetch_one(conn, "SELECT id, loyalty_points FROM customers WHERE id = ?", (customer_id,))
            if not customer:
                raise DomainError(f"Customer {customer_id} does not exist.")

        resolved_items: list[dict[str, Any]] = []
        for entry in items:
            product_id = entry.get("product_id")
            quantity = entry.get("quantity")
            if not isinstance(product_id, int) or not isinstance(quantity, int) or quantity <= 0:
                raise DomainError("Each item must have a valid integer product_id and positive quantity.")

            product = db.fetch_one(
                conn,
                "SELECT id, name, unit_price, stock_quantity FROM products WHERE id = ?",
                (product_id,),
            )
            if not product:
                raise DomainError(f"Product {product_id} does not exist.")
            if product["stock_quantity"] < quantity:
                raise DomainError(
                    f"Insufficient stock for {product['name']}: available {product['stock_quantity']}, requested {quantity}."
                )

            resolved_items.append(
                {
                    "product_id": product["id"],
                    "product_name": product["name"],
                    "quantity": quantity,
                    "unit_price": int(product["unit_price"]),
                    "line_total": int(product["unit_price"]) * quantity,
                }
            )

        totals = compute_sale_totals(resolved_items, vat_rate=vat_rate, loyalty_rate_rwf=loyalty_rate_rwf)
        points_earned = totals["points_earned"] if customer_id is not None else 0

        sale_id = db.insert_returning_id(
            conn,
            """
            INSERT INTO sales (branch_id, customer_id, subtotal, vat_amount, total_amount, points_earned)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                branch_id,
                customer_id,
                totals["subtotal"],
                totals["vat_amount"],
                totals["total_amount"],
                points_earned,
            ),
        )

        for item in resolved_items:
            db.execute(
                conn,
                """
                INSERT INTO sale_items (sale_id, product_id, quantity, unit_price, line_total)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sale_id, item["product_id"], item["quantity"], item["unit_price"], item["line_total"]),
            )
            db.execute(
                conn,
                "UPDATE products SET stock_quantity = stock_quantity - ? WHERE id = ?",
                (item["quantity"], item["product_id"]),
            )

        if customer_id is not None and points_earned > 0:
            db.execute(
                conn,
                "UPDATE customers SET loyalty_points = loyalty_points + ? WHERE id = ?",
                (points_earned, customer_id),
            )

        sale = db.fetch_one(conn, "SELECT * FROM sales WHERE id = ?", (sale_id,))
        if sale is None:
            raise DomainError("Failed to retrieve created sale.")
        sale["items"] = resolved_items
        return sale


def receive_purchase_order(db: Database, order_id: int) -> dict[str, Any]:
    """Mark a supplier purchase order as RECEIVED and increment product inventory."""
    with db.connection() as conn:
        order = db.fetch_one(conn, "SELECT * FROM purchase_orders WHERE id = ?", (order_id,))
        if not order:
            raise DomainError(f"Purchase order {order_id} does not exist.")
        if order["status"] == "RECEIVED":
            raise DomainError(f"Purchase order {order_id} has already been received.")

        db.execute(
            conn,
            "UPDATE purchase_orders SET status = 'RECEIVED', received_at = CURRENT_TIMESTAMP WHERE id = ?",
            (order_id,),
        )
        db.execute(
            conn,
            "UPDATE products SET stock_quantity = stock_quantity + ? WHERE id = ?",
            (order["quantity"], order["product_id"]),
        )
        updated = db.fetch_one(conn, "SELECT * FROM purchase_orders WHERE id = ?", (order_id,))
        return updated or order
