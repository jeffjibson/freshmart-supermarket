"""REST API routes for FreshMart Supermarket Management System."""

from datetime import date
from flask import Blueprint, current_app, g, jsonify, request

from .auth import authenticate_user, get_bearer_token, revoke_token, roles_required
from .services import DomainError, get_loyalty_tier, process_pos_sale, receive_purchase_order

api_bp = Blueprint("api", __name__)


def _db():
    return current_app.extensions["freshmart_db"]


@api_bp.get("/health")
def health():
    """Liveness probe endpoint."""
    return jsonify(
        {
            "status": "healthy",
            "service": "freshmart-api",
            "version": current_app.config["APP_VERSION"],
            "environment": current_app.config["APP_ENV"],
        }
    ), 200


@api_bp.get("/ready")
def ready():
    """Readiness probe endpoint checking database connectivity."""
    try:
        ok = _db().ping()
        if ok:
            return jsonify({"status": "ready", "database": "connected"}), 200
        return jsonify({"status": "not_ready", "database": "unreachable"}), 503
    except Exception as exc:  # pragma: no cover - defensive probe error handling
        return jsonify({"status": "not_ready", "error": str(exc)}), 503


@api_bp.post("/api/auth/login")
def login():
    """Authenticate a FreshMart staff user and return a bearer token."""
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", ""))
    password = str(data.get("password", ""))

    result = authenticate_user(_db(), username, password)
    if not result:
        return jsonify({"error": "Invalid username or password."}), 401

    token, user = result
    return jsonify({"token": token, "user": user}), 200


@api_bp.post("/api/auth/logout")
def logout():
    """Invalidate the caller's session token."""
    token = get_bearer_token()
    revoke_token(_db(), token)
    return jsonify({"status": "logged_out"}), 200


@api_bp.get("/api/auth/me")
@roles_required()
def current_user():
    """Return the currently authenticated user profile."""
    return jsonify({"user": g.current_user}), 200


@api_bp.get("/api/users")
@roles_required("admin")
def list_users():
    """List FreshMart staff accounts (admin only)."""
    with _db().connection() as conn:
        users = _db().fetch_all(
            conn,
            "SELECT id, username, full_name, role, created_at FROM users ORDER BY id",
        )
    return jsonify({"users": users}), 200


@api_bp.get("/api/branches")
@roles_required("admin", "cashier", "inventory_manager")
def list_branches():
    """List all FreshMart branches in Kigali."""
    with _db().connection() as conn:
        branches = _db().fetch_all(conn, "SELECT id, code, name, location FROM branches ORDER BY id")
    return jsonify({"branches": branches}), 200


@api_bp.get("/api/products")
@roles_required("admin", "cashier", "inventory_manager")
def list_products():
    """List inventory products, optionally filtered by branch_id or low_stock=true."""
    branch_id = request.args.get("branch_id", type=int)
    low_stock = request.args.get("low_stock", "false").lower() == "true"

    query = """
        SELECT p.id, p.sku, p.name, p.category, p.unit_price, p.stock_quantity,
               p.reorder_level, p.branch_id, b.name AS branch_name
        FROM products p
        JOIN branches b ON b.id = p.branch_id
        WHERE 1 = 1
    """
    params: list[object] = []
    if branch_id is not None:
        query += " AND p.branch_id = ?"
        params.append(branch_id)
    if low_stock:
        query += " AND p.stock_quantity <= p.reorder_level"
    query += " ORDER BY p.id"

    with _db().connection() as conn:
        rows = _db().fetch_all(conn, query, tuple(params))
    for row in rows:
        row["low_stock"] = row["stock_quantity"] <= row["reorder_level"]
    return jsonify({"products": rows}), 200


@api_bp.post("/api/products")
@roles_required("admin", "inventory_manager")
def create_product():
    """Add a new product to branch inventory."""
    data = request.get_json(silent=True) or {}
    required = ("sku", "name", "category", "unit_price", "branch_id")
    missing = [field for field in required if field not in data]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    unit_price = data["unit_price"]
    stock_quantity = data.get("stock_quantity", 0)
    reorder_level = data.get("reorder_level", 10)
    if not isinstance(unit_price, int) or unit_price < 0:
        return jsonify({"error": "unit_price must be a non-negative integer."}), 400
    if not isinstance(stock_quantity, int) or stock_quantity < 0:
        return jsonify({"error": "stock_quantity must be a non-negative integer."}), 400

    db = _db()
    try:
        with db.connection() as conn:
            product_id = db.insert_returning_id(
                conn,
                """
                INSERT INTO products (sku, name, category, unit_price, stock_quantity, reorder_level, branch_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(data["sku"]).strip(),
                    str(data["name"]).strip(),
                    str(data["category"]).strip(),
                    unit_price,
                    stock_quantity,
                    int(reorder_level),
                    int(data["branch_id"]),
                ),
            )
            product = db.fetch_one(conn, "SELECT * FROM products WHERE id = ?", (product_id,))
        return jsonify({"product": product}), 201
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.patch("/api/products/<int:product_id>/stock")
@roles_required("admin", "inventory_manager")
def adjust_product_stock(product_id: int):
    """Adjust stock quantity by delta (positive restock or negative shrinkage)."""
    data = request.get_json(silent=True) or {}
    delta = data.get("delta")
    if not isinstance(delta, int) or delta == 0:
        return jsonify({"error": "delta must be a non-zero integer."}), 400

    db = _db()
    with db.connection() as conn:
        product = db.fetch_one(conn, "SELECT * FROM products WHERE id = ?", (product_id,))
        if not product:
            return jsonify({"error": "Product not found."}), 404
        new_qty = product["stock_quantity"] + delta
        if new_qty < 0:
            return jsonify({"error": "Stock quantity cannot become negative."}), 400
        db.execute(conn, "UPDATE products SET stock_quantity = ? WHERE id = ?", (new_qty, product_id))
        updated = db.fetch_one(conn, "SELECT * FROM products WHERE id = ?", (product_id,))
    return jsonify({"product": updated}), 200


@api_bp.get("/api/customers")
@roles_required("admin", "cashier")
def list_customers():
    """List loyalty customers with computed loyalty tiers."""
    with _db().connection() as conn:
        customers = _db().fetch_all(conn, "SELECT * FROM customers ORDER BY loyalty_points DESC, id ASC")
    for customer in customers:
        customer["tier"] = get_loyalty_tier(int(customer["loyalty_points"]))
    return jsonify({"customers": customers}), 200


@api_bp.post("/api/customers")
@roles_required("admin", "cashier")
def create_customer():
    """Register a new FreshMart loyalty customer."""
    data = request.get_json(silent=True) or {}
    full_name = str(data.get("full_name", "")).strip()
    phone = str(data.get("phone", "")).strip()
    email = str(data.get("email", "")).strip() or None
    if not full_name or not phone:
        return jsonify({"error": "full_name and phone are required."}), 400

    db = _db()
    try:
        with db.connection() as conn:
            customer_id = db.insert_returning_id(
                conn,
                "INSERT INTO customers (full_name, phone, email, loyalty_points) VALUES (?, ?, ?, 0)",
                (full_name, phone, email),
            )
            customer = db.fetch_one(conn, "SELECT * FROM customers WHERE id = ?", (customer_id,))
        if customer:
            customer["tier"] = get_loyalty_tier(int(customer["loyalty_points"]))
        return jsonify({"customer": customer}), 201
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.get("/api/suppliers")
@roles_required("admin", "inventory_manager")
def list_suppliers():
    """List registered FreshMart suppliers."""
    with _db().connection() as conn:
        suppliers = _db().fetch_all(conn, "SELECT * FROM suppliers ORDER BY id")
    return jsonify({"suppliers": suppliers}), 200


@api_bp.get("/api/purchase-orders")
@roles_required("admin", "inventory_manager")
def list_purchase_orders():
    """List supplier purchase orders."""
    query = """
        SELECT po.id, po.supplier_id, s.name AS supplier_name,
               po.product_id, p.name AS product_name,
               po.branch_id, b.name AS branch_name,
               po.quantity, po.unit_cost, po.status, po.created_at, po.received_at
        FROM purchase_orders po
        JOIN suppliers s ON s.id = po.supplier_id
        JOIN products p ON p.id = po.product_id
        JOIN branches b ON b.id = po.branch_id
        ORDER BY po.id DESC
    """
    with _db().connection() as conn:
        orders = _db().fetch_all(conn, query)
    return jsonify({"purchase_orders": orders}), 200


@api_bp.post("/api/purchase-orders")
@roles_required("admin", "inventory_manager")
def create_purchase_order():
    """Create a new supplier restock purchase order."""
    data = request.get_json(silent=True) or {}
    required = ("supplier_id", "product_id", "branch_id", "quantity", "unit_cost")
    missing = [field for field in required if field not in data]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    quantity = data["quantity"]
    unit_cost = data["unit_cost"]
    if not isinstance(quantity, int) or quantity <= 0:
        return jsonify({"error": "quantity must be a positive integer."}), 400
    if not isinstance(unit_cost, int) or unit_cost < 0:
        return jsonify({"error": "unit_cost must be a non-negative integer."}), 400

    db = _db()
    try:
        with db.connection() as conn:
            order_id = db.insert_returning_id(
                conn,
                """
                INSERT INTO purchase_orders (supplier_id, product_id, branch_id, quantity, unit_cost, status)
                VALUES (?, ?, ?, ?, ?, 'ORDERED')
                """,
                (
                    int(data["supplier_id"]),
                    int(data["product_id"]),
                    int(data["branch_id"]),
                    quantity,
                    unit_cost,
                ),
            )
            order = db.fetch_one(conn, "SELECT * FROM purchase_orders WHERE id = ?", (order_id,))
        return jsonify({"purchase_order": order}), 201
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.post("/api/purchase-orders/<int:order_id>/receive")
@roles_required("admin", "inventory_manager")
def receive_order(order_id: int):
    """Receive a supplier purchase order and update inventory stock."""
    try:
        order = receive_purchase_order(_db(), order_id)
        return jsonify({"purchase_order": order}), 200
    except DomainError as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.get("/api/sales")
@roles_required("admin", "cashier")
def list_sales():
    """List recent POS sales transactions."""
    branch_id = request.args.get("branch_id", type=int)
    query = """
        SELECT s.id, s.branch_id, b.name AS branch_name,
               s.customer_id, c.full_name AS customer_name,
               s.subtotal, s.vat_amount, s.total_amount, s.points_earned,
               CAST(s.sale_date AS TEXT) AS sale_date, s.created_at
        FROM sales s
        JOIN branches b ON b.id = s.branch_id
        LEFT JOIN customers c ON c.id = s.customer_id
        WHERE 1 = 1
    """
    params: list[object] = []
    if branch_id is not None:
        query += " AND s.branch_id = ?"
        params.append(branch_id)
    query += " ORDER BY s.id DESC LIMIT 50"

    with _db().connection() as conn:
        sales = _db().fetch_all(conn, query, tuple(params))
    return jsonify({"sales": sales}), 200


@api_bp.post("/api/sales")
@roles_required("admin", "cashier")
def create_sale():
    """Process a POS checkout transaction."""
    data = request.get_json(silent=True) or {}
    branch_id = data.get("branch_id")
    items = data.get("items")
    customer_id = data.get("customer_id")

    if not isinstance(branch_id, int):
        return jsonify({"error": "branch_id must be an integer."}), 400
    if not isinstance(items, list):
        return jsonify({"error": "items must be a list."}), 400

    try:
        sale = process_pos_sale(
            db=_db(),
            branch_id=branch_id,
            items=items,
            customer_id=customer_id,
            vat_rate=current_app.config["VAT_RATE"],
            loyalty_rate_rwf=current_app.config["LOYALTY_RATE_RWF"],
        )
        return jsonify({"sale": sale}), 201
    except DomainError as exc:
        return jsonify({"error": str(exc)}), 400


@api_bp.get("/api/reports/daily-sales")
@roles_required("admin")
def daily_sales_report():
    """Generate daily sales report across all three Kigali branches (admin only)."""
    report_date = request.args.get("date") or date.today().isoformat()
    db = _db()
    with db.connection() as conn:
        summary = db.fetch_one(
            conn,
            """
            SELECT COUNT(*) AS transaction_count,
                   COALESCE(SUM(subtotal), 0) AS total_subtotal,
                   COALESCE(SUM(vat_amount), 0) AS total_vat,
                   COALESCE(SUM(total_amount), 0) AS total_revenue,
                   COALESCE(SUM(points_earned), 0) AS total_points_awarded
            FROM sales
            WHERE CAST(sale_date AS TEXT) = ?
            """,
            (report_date,),
        )
        by_branch = db.fetch_all(
            conn,
            """
            SELECT b.id AS branch_id, b.code, b.name AS branch_name,
                   COUNT(s.id) AS transaction_count,
                   COALESCE(SUM(s.total_amount), 0) AS revenue
            FROM branches b
            LEFT JOIN sales s
              ON s.branch_id = b.id AND CAST(s.sale_date AS TEXT) = ?
            GROUP BY b.id, b.code, b.name
            ORDER BY b.id
            """,
            (report_date,),
        )
        low_stock_count_row = db.fetch_one(
            conn,
            "SELECT COUNT(*) AS cnt FROM products WHERE stock_quantity <= reorder_level",
        )
    return jsonify(
        {
            "date": report_date,
            "summary": summary,
            "by_branch": by_branch,
            "low_stock_alerts": int(low_stock_count_row["cnt"]) if low_stock_count_row else 0,
        }
    ), 200
