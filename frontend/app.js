const ROLE_TABS = {
  admin: ["pos", "inventory", "suppliers", "loyalty", "reports"],
  cashier: ["pos", "loyalty"],
  inventory_manager: ["inventory", "suppliers"],
};

const ROLE_LABELS = {
  admin: "Admin",
  cashier: "Cashier",
  inventory_manager: "Inventory Manager",
};

const state = {
  token: localStorage.getItem("freshmart_token") || "",
  user: null,
  branches: [],
  products: [],
  customers: [],
  suppliers: [],
  orders: [],
  cart: [],
  selectedBranchId: null,
};

function formatRwf(amount) {
  return `${Number(amount || 0).toLocaleString()} RWF`;
}

function showToast(message, isError = false) {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.className = isError ? "toast error" : "toast";
  setTimeout(() => {
    toast.className = "toast hidden";
  }, 4000);
}

function clearElement(el) {
  while (el.firstChild) {
    el.removeChild(el.firstChild);
  }
}

async function apiFetch(url, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  const resp = await fetch(url, {
    ...options,
    headers,
  });
  const data = await resp.json();
  if (resp.status === 401 && url !== "/api/auth/login") {
    clearSession();
    throw new Error(data.error || "Session expired. Please sign in again.");
  }
  if (!resp.ok) {
    throw new Error(data.error || `Request failed (${resp.status})`);
  }
  return data;
}

function setSession(token, user) {
  state.token = token;
  state.user = user;
  localStorage.setItem("freshmart_token", token);
}

function clearSession() {
  state.token = "";
  state.user = null;
  state.cart = [];
  localStorage.removeItem("freshmart_token");
  document.getElementById("appShell").classList.add("hidden");
  document.getElementById("branchControl").classList.add("hidden");
  document.getElementById("userBadge").classList.add("hidden");
  document.getElementById("logoutBtn").classList.add("hidden");
  document.getElementById("loginSection").classList.remove("hidden");
}

function activateTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabName}`);
  });
}

function applyRolePermissions(role) {
  const allowed = ROLE_TABS[role] || [];
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    const isAllowed = allowed.includes(btn.dataset.tab);
    btn.classList.toggle("hidden", !isAllowed);
  });
  if (allowed.length > 0) {
    activateTab(allowed[0]);
  }
}

async function checkHealth() {
  const pill = document.getElementById("apiStatus");
  try {
    const data = await apiFetch("/health");
    pill.textContent = `API Online • v${data.version}`;
    pill.className = "status-pill";
  } catch {
    pill.textContent = "API Offline";
    pill.className = "status-pill error";
  }
}

async function loadBranches() {
  const data = await apiFetch("/api/branches");
  state.branches = data.branches;
  const select = document.getElementById("branchSelect");
  clearElement(select);
  state.branches.forEach((b) => {
    const opt = document.createElement("option");
    opt.value = b.id;
    opt.textContent = `${b.name} (${b.code})`;
    select.appendChild(opt);
  });
  if (!state.selectedBranchId && state.branches.length > 0) {
    state.selectedBranchId = state.branches[0].id;
  }
  select.value = state.selectedBranchId;
}

async function loadProducts() {
  const lowOnly = document.getElementById("lowStockOnly").checked;
  const allData = await apiFetch("/api/products");
  state.products = allData.products;

  renderPosProducts();
  renderInventoryTable(lowOnly ? state.products.filter((p) => p.low_stock) : state.products);
  populateOrderProducts();
}

function renderPosProducts() {
  const grid = document.getElementById("posProductGrid");
  clearElement(grid);

  const branchProducts = state.products.filter((p) => p.branch_id === Number(state.selectedBranchId));
  if (branchProducts.length === 0) {
    const empty = document.createElement("p");
    empty.textContent = "No products stocked in this branch yet.";
    grid.appendChild(empty);
    return;
  }

  branchProducts.forEach((p) => {
    const card = document.createElement("div");
    card.className = "product-card";

    const title = document.createElement("h3");
    title.textContent = p.name;

    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = `${p.category} • Stock: ${p.stock_quantity}`;

    const price = document.createElement("div");
    price.className = "price";
    price.textContent = formatRwf(p.unit_price);

    const btn = document.createElement("button");
    btn.className = "btn btn-primary btn-sm";
    btn.textContent = p.stock_quantity > 0 ? "Add to Basket" : "Out of Stock";
    btn.disabled = p.stock_quantity <= 0;
    btn.addEventListener("click", () => addToCart(p));

    card.append(title, meta, price, btn);
    grid.appendChild(card);
  });
}

function addToCart(product) {
  const existing = state.cart.find((item) => item.product_id === product.id);
  if (existing) {
    if (existing.quantity >= product.stock_quantity) {
      showToast(`Only ${product.stock_quantity} units available in stock.`, true);
      return;
    }
    existing.quantity += 1;
  } else {
    state.cart.push({
      product_id: product.id,
      name: product.name,
      unit_price: product.unit_price,
      quantity: 1,
    });
  }
  renderCart();
}

function renderCart() {
  const list = document.getElementById("cartItems");
  clearElement(list);

  let subtotal = 0;
  state.cart.forEach((item, idx) => {
    subtotal += item.unit_price * item.quantity;
    const li = document.createElement("li");

    const label = document.createElement("span");
    label.textContent = `${item.name} x${item.quantity}`;

    const right = document.createElement("span");
    right.textContent = `${formatRwf(item.unit_price * item.quantity)} `;
    const removeBtn = document.createElement("button");
    removeBtn.className = "btn btn-secondary btn-sm";
    removeBtn.textContent = "×";
    removeBtn.addEventListener("click", () => {
      state.cart.splice(idx, 1);
      renderCart();
    });
    right.appendChild(removeBtn);

    li.append(label, right);
    list.appendChild(li);
  });

  const vat = Math.round(subtotal * 0.18);
  document.getElementById("cartSubtotal").textContent = formatRwf(subtotal);
  document.getElementById("cartVat").textContent = formatRwf(vat);
  document.getElementById("cartTotal").textContent = formatRwf(subtotal + vat);
}

async function checkoutSale() {
  if (state.cart.length === 0) {
    showToast("Basket is empty.", true);
    return;
  }
  const customerVal = document.getElementById("posCustomerSelect").value;
  const payload = {
    branch_id: Number(state.selectedBranchId),
    customer_id: customerVal ? Number(customerVal) : null,
    items: state.cart.map((c) => ({ product_id: c.product_id, quantity: c.quantity })),
  };
  try {
    const res = await apiFetch("/api/sales", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.cart = [];
    renderCart();
    showToast(`Sale #${res.sale.id} completed (${formatRwf(res.sale.total_amount)}).`);
    const refreshes = [loadProducts(), loadCustomers()];
    if (state.user && state.user.role === "admin") {
      refreshes.push(loadReports());
    }
    await Promise.all(refreshes);
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderInventoryTable(products) {
  const tbody = document.getElementById("inventoryTableBody");
  clearElement(tbody);

  products.forEach((p) => {
    const tr = document.createElement("tr");
    const cells = [p.sku, p.name, p.branch_name, formatRwf(p.unit_price)];
    cells.forEach((val) => {
      const td = document.createElement("td");
      td.textContent = val;
      tr.appendChild(td);
    });

    const stockTd = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = p.low_stock ? "badge badge-low" : "badge badge-ok";
    badge.textContent = p.low_stock ? `${p.stock_quantity} (LOW)` : `${p.stock_quantity}`;
    stockTd.appendChild(badge);
    tr.appendChild(stockTd);

    const actionTd = document.createElement("td");
    const btn = document.createElement("button");
    btn.className = "btn btn-secondary btn-sm";
    btn.textContent = "+10 Stock";
    btn.addEventListener("click", async () => {
      try {
        await apiFetch(`/api/products/${p.id}/stock`, {
          method: "PATCH",
          body: JSON.stringify({ delta: 10 }),
        });
        showToast(`Added +10 units to ${p.name}.`);
        await loadProducts();
      } catch (err) {
        showToast(err.message, true);
      }
    });
    actionTd.appendChild(btn);
    tr.appendChild(actionTd);
    tbody.appendChild(tr);
  });
}

async function loadCustomers() {
  const data = await apiFetch("/api/customers");
  state.customers = data.customers;

  const select = document.getElementById("posCustomerSelect");
  clearElement(select);
  const walkin = document.createElement("option");
  walkin.value = "";
  walkin.textContent = "Walk-in Customer";
  select.appendChild(walkin);

  const tbody = document.getElementById("customersTableBody");
  clearElement(tbody);

  state.customers.forEach((c) => {
    const opt = document.createElement("option");
    opt.value = c.id;
    opt.textContent = `${c.full_name} (${c.loyalty_points} pts)`;
    select.appendChild(opt);

    const tr = document.createElement("tr");
    [c.full_name, c.phone, String(c.loyalty_points)].forEach((txt) => {
      const td = document.createElement("td");
      td.textContent = txt;
      tr.appendChild(td);
    });
    const tierTd = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = `badge badge-${c.tier.toLowerCase()}`;
    badge.textContent = c.tier;
    tierTd.appendChild(badge);
    tr.appendChild(tierTd);
    tbody.appendChild(tr);
  });
}

async function loadSuppliersAndOrders() {
  const [supData, ordData] = await Promise.all([
    apiFetch("/api/suppliers"),
    apiFetch("/api/purchase-orders"),
  ]);
  state.suppliers = supData.suppliers;
  state.orders = ordData.purchase_orders;

  const supSelect = document.getElementById("orderSupplierSelect");
  clearElement(supSelect);
  state.suppliers.forEach((s) => {
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = s.name;
    supSelect.appendChild(opt);
  });

  const tbody = document.getElementById("ordersTableBody");
  clearElement(tbody);
  state.orders.forEach((o) => {
    const tr = document.createElement("tr");
    [`#${o.id}`, o.supplier_name, o.product_name, String(o.quantity), o.status].forEach((val) => {
      const td = document.createElement("td");
      td.textContent = val;
      tr.appendChild(td);
    });
    const actTd = document.createElement("td");
    if (o.status === "ORDERED") {
      const btn = document.createElement("button");
      btn.className = "btn btn-primary btn-sm";
      btn.textContent = "Receive";
      btn.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/purchase-orders/${o.id}/receive`, { method: "POST" });
          showToast(`Order #${o.id} received and stock updated.`);
          await Promise.all([loadSuppliersAndOrders(), loadProducts()]);
        } catch (err) {
          showToast(err.message, true);
        }
      });
      actTd.appendChild(btn);
    } else {
      actTd.textContent = "Completed";
    }
    tr.appendChild(actTd);
    tbody.appendChild(tr);
  });
}

function populateOrderProducts() {
  const sel = document.getElementById("orderProductSelect");
  clearElement(sel);
  state.products.forEach((p) => {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = `${p.name} (${p.branch_name})`;
    sel.appendChild(opt);
  });
}

async function loadReports() {
  const [report, salesData, usersData] = await Promise.all([
    apiFetch("/api/reports/daily-sales"),
    apiFetch("/api/sales"),
    apiFetch("/api/users"),
  ]);

  document.getElementById("kpiRevenue").textContent = formatRwf(report.summary.total_revenue);
  document.getElementById("kpiTransactions").textContent = String(report.summary.transaction_count);
  document.getElementById("kpiVat").textContent = formatRwf(report.summary.total_vat);
  document.getElementById("kpiLowStock").textContent = String(report.low_stock_alerts);

  const branchBody = document.getElementById("branchReportBody");
  clearElement(branchBody);
  report.by_branch.forEach((b) => {
    const tr = document.createElement("tr");
    [b.code, b.branch_name, String(b.transaction_count), formatRwf(b.revenue)].forEach((val) => {
      const td = document.createElement("td");
      td.textContent = val;
      tr.appendChild(td);
    });
    branchBody.appendChild(tr);
  });

  const salesBody = document.getElementById("recentSalesBody");
  clearElement(salesBody);
  salesData.sales.slice(0, 10).forEach((s) => {
    const tr = document.createElement("tr");
    [`#${s.id}`, s.branch_name, s.customer_name || "Walk-in", formatRwf(s.total_amount)].forEach((val) => {
      const td = document.createElement("td");
      td.textContent = val;
      tr.appendChild(td);
    });
    salesBody.appendChild(tr);
  });

  const usersBody = document.getElementById("usersTableBody");
  clearElement(usersBody);
  usersData.users.forEach((u) => {
    const tr = document.createElement("tr");
    [u.username, u.full_name, ROLE_LABELS[u.role] || u.role].forEach((val) => {
      const td = document.createElement("td");
      td.textContent = val;
      tr.appendChild(td);
    });
    usersBody.appendChild(tr);
  });
}

async function enterDashboard(user) {
  state.user = user;
  document.getElementById("loginSection").classList.add("hidden");
  document.getElementById("loginError").classList.add("hidden");
  document.getElementById("appShell").classList.remove("hidden");
  document.getElementById("branchControl").classList.remove("hidden");

  const badge = document.getElementById("userBadge");
  badge.textContent = `${user.full_name} (${ROLE_LABELS[user.role] || user.role})`;
  badge.classList.remove("hidden");
  document.getElementById("logoutBtn").classList.remove("hidden");

  applyRolePermissions(user.role);
  await loadBranches();
  await loadProducts();

  const tasks = [];
  if (user.role === "admin" || user.role === "cashier") {
    tasks.push(loadCustomers());
  }
  if (user.role === "admin" || user.role === "inventory_manager") {
    tasks.push(loadSuppliersAndOrders());
  }
  if (user.role === "admin") {
    tasks.push(loadReports());
  }
  await Promise.all(tasks);
}

function setupEventListeners() {
  document.querySelectorAll(".demo-fill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("loginUsername").value = btn.dataset.user;
      document.getElementById("loginPassword").value = btn.dataset.pass;
    });
  });

  document.getElementById("loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errBox = document.getElementById("loginError");
    errBox.classList.add("hidden");
    const username = document.getElementById("loginUsername").value.trim();
    const password = document.getElementById("loginPassword").value;

    try {
      const res = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setSession(res.token, res.user);
      e.target.reset();
      await enterDashboard(res.user);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    }
  });

  document.getElementById("logoutBtn").addEventListener("click", async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // Ignore logout network error and clear local session regardless
    }
    clearSession();
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => activateTab(btn.dataset.tab));
  });

  document.getElementById("branchSelect").addEventListener("change", (e) => {
    state.selectedBranchId = Number(e.target.value);
    state.cart = [];
    renderCart();
    renderPosProducts();
  });

  document.getElementById("refreshPosBtn").addEventListener("click", loadProducts);
  document.getElementById("clearCartBtn").addEventListener("click", () => {
    state.cart = [];
    renderCart();
  });
  document.getElementById("checkoutBtn").addEventListener("click", checkoutSale);
  document.getElementById("lowStockOnly").addEventListener("change", loadProducts);

  document.getElementById("addProductForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = new FormData(e.target);
    try {
      await apiFetch("/api/products", {
        method: "POST",
        body: JSON.stringify({
          sku: form.get("sku"),
          name: form.get("name"),
          category: form.get("category"),
          unit_price: Number(form.get("unit_price")),
          stock_quantity: Number(form.get("stock_quantity")),
          reorder_level: Number(form.get("reorder_level")),
          branch_id: Number(state.selectedBranchId),
        }),
      });
      e.target.reset();
      showToast("Product added to inventory.");
      await loadProducts();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("createOrderForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = new FormData(e.target);
    const productId = Number(form.get("product_id"));
    const product = state.products.find((p) => p.id === productId);
    try {
      await apiFetch("/api/purchase-orders", {
        method: "POST",
        body: JSON.stringify({
          supplier_id: Number(form.get("supplier_id")),
          product_id: productId,
          branch_id: product ? product.branch_id : Number(state.selectedBranchId),
          quantity: Number(form.get("quantity")),
          unit_cost: Number(form.get("unit_cost")),
        }),
      });
      showToast("Supplier purchase order placed.");
      await loadSuppliersAndOrders();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("addCustomerForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = new FormData(e.target);
    try {
      await apiFetch("/api/customers", {
        method: "POST",
        body: JSON.stringify({
          full_name: form.get("full_name"),
          phone: form.get("phone"),
          email: form.get("email"),
        }),
      });
      e.target.reset();
      showToast("Loyalty customer registered.");
      await loadCustomers();
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

async function init() {
  setupEventListeners();
  await checkHealth();
  if (state.token) {
    try {
      const me = await apiFetch("/api/auth/me");
      await enterDashboard(me.user);
      return;
    } catch {
      clearSession();
    }
  }
}

init();
