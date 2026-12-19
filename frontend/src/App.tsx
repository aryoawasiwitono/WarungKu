import { useEffect, useState, type ReactNode } from "react";
import * as api from "./api";

type Role = "pemilik" | "kasir";
type Screen =
  | "home"
  | "cashier"
  | "payment"
  | "success"
  | "products"
  | "debts"
  | "reports"
  | "stock-in"
  | "stocktake"
  | "waste"
  | "restock"
  | "expenses"
  | "history"
  | "supplier-debts";

type Product = {
  id: number;
  name: string;
  sell: number;
  buy: number;
  stock: number;
  min: number;
  unit: string;
  frequent: boolean;
  active: boolean;
  sold: boolean;
};

type Line = { productId: number; name: string; qty: number; sell: number; buy: number };
type Transaction = {
  id: number;
  date: string;
  time: string;
  lines: Line[];
  total: number;
  method: "Tunai" | "Kasbon";
  customer?: string;
  cancelled?: boolean;
  cancelReason?: string;
};
type DebtEntry = {
  id: number;
  date: string;
  label: string;
  amount: number;
  kind: "debt" | "payment";
};
type Customer = { id: number; name: string; entries: DebtEntry[] };
type Expense = { id: number; category: string; amount: number; date: string; note: string };
type Adjustment = { id: number; date: string; product: string; diff: number; reason: string; kind: "opname" | "rusak" };
type StockInEntry = {
  id: number;
  date: string;
  product: string;
  qty: number;
  supplier: string;
  buy: number;
  paid: boolean;
  due: string | null;
};

// Tanggal hari ini menurut WIB (UTC+7), bukan UTC, supaya jam 00.00-07.00 WIB tidak dianggap "kemarin".
const today = new Date(Date.now() + 7 * 3600 * 1000).toISOString().slice(0, 10);
// Data barang kini datang dari backend (backend/server.py), bukan daftar contoh.
// Kolom yang belum ada di backend: frequent ("Sering dijual") belum ada datanya.
// sold diisi true agar tombol "Nonaktifkan barang" muncul (backend mengizinkan menonaktifkan barang mana pun).
const fromApi = (p: api.ApiProduct): Product => ({
  id: p.id,
  name: p.name,
  sell: p.sell_price,
  buy: p.buy_price ?? 0,
  stock: p.stock,
  min: p.min_stock,
  unit: p.unit,
  frequent: false,
  active: p.active,
  sold: true,
});
let toastTimer: number | undefined;
const errorMessage = (e: unknown) => (e instanceof Error ? e.message : "Terjadi kesalahan");
// Semua fitur (US-1 sampai US-14) sudah tersambung ke backend; tidak ada lagi layar demo.
// Mengubah transaksi dari server menjadi bentuk yang dipakai layar Riwayat.
const fromSale = (sale: api.ApiSaleFull): Transaction => ({
  id: sale.id,
  date: sale.created_at.slice(0, 10),
  time: sale.created_at.slice(11, 16),
  lines: sale.items.map((i) => ({ productId: i.product_id, name: i.name, qty: i.qty, sell: i.sell_price, buy: 0 })),
  total: sale.total,
  method: sale.method,
  customer: sale.customer_name ?? undefined,
  cancelled: sale.status === "batal",
  cancelReason: sale.cancel_reason ?? undefined,
});

const rupiah = (value: number) => `Rp ${Math.round(value).toLocaleString("id-ID")}`;
const shortDate = (value: string) =>
  new Date(`${value}T12:00:00`).toLocaleDateString("id-ID", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
const debtTotal = (customer: Customer) =>
  customer.entries.reduce(
    (sum, entry) => sum + (entry.kind === "debt" ? entry.amount : -entry.amount),
    0,
  );

function Icon({ name, size = 22 }: { name: string; size?: number }) {
  const paths: Record<string, ReactNode> = {
    home: (
      <>
        <path d="M3 11 12 4l9 7" />
        <path d="M5 10v10h14V10M9 20v-6h6v6" />
      </>
    ),
    cart: (
      <>
        <path d="M3 4h2l2.2 10.2a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.6L20 7H6" />
        <circle cx="10" cy="20" r="1" />
        <circle cx="18" cy="20" r="1" />
      </>
    ),
    box: (
      <>
        <path d="m4 7 8-4 8 4-8 4-8-4Z" />
        <path d="M4 7v10l8 4 8-4V7M12 11v10" />
      </>
    ),
    book: (
      <>
        <path d="M4 5a3 3 0 0 1 3-3h5v18H7a3 3 0 0 0-3 2V5ZM20 5a3 3 0 0 0-3-3h-5v18h5a3 3 0 0 1 3 2V5Z" />
      </>
    ),
    chart: (
      <>
        <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />
      </>
    ),
    logout: (
      <>
        <path d="M10 4H4v16h6M14 8l4 4-4 4M18 12H8" />
      </>
    ),
    search: (
      <>
        <circle cx="11" cy="11" r="7" />
        <path d="m20 20-4-4" />
      </>
    ),
    arrow: <path d="m15 18-6-6 6-6" />,
    plus: <path d="M12 5v14M5 12h14" />,
    minus: <path d="M5 12h14" />,
    check: <path d="m5 12 4 4L19 6" />,
    wallet: (
      <>
        <path d="M3 6h15a2 2 0 0 1 2 2v11H5a2 2 0 0 1-2-2V6Z" />
        <path d="M3 7V5a2 2 0 0 1 2-2h11v3M15 11h5v4h-5a2 2 0 0 1 0-4Z" />
      </>
    ),
    alert: (
      <>
        <path d="M12 3 2.5 20h19L12 3Z" />
        <path d="M12 9v5M12 17v.1" />
      </>
    ),
    history: (
      <>
        <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
        <path d="M3 3v5h5M12 7v5l3 2" />
      </>
    ),
    money: (
      <>
        <rect x="3" y="5" width="18" height="14" rx="2" />
        <circle cx="12" cy="12" r="3" />
        <path d="M7 9H5v2M17 15h2v-2" />
      </>
    ),
    clipboard: (
      <>
        <path d="M9 5H6a2 2 0 0 0-2 2v14h16V7a2 2 0 0 0-2-2h-3" />
        <rect x="9" y="3" width="6" height="4" rx="1" />
        <path d="M8 12h8M8 16h5" />
      </>
    ),
    trash: (
      <>
        <path d="M4 7h16M9 7V4h6v3M7 7l1 14h8l1-14M10 11v6M14 11v6" />
      </>
    ),
    edit: (
      <>
        <path d="m4 20 4-.8L19 8.3 15.7 5 4.8 15.8 4 20ZM14 6.5l3.5 3.5" />
      </>
    ),
    user: (
      <>
        <circle cx="12" cy="8" r="4" />
        <path d="M4 21a8 8 0 0 1 16 0" />
      </>
    ),
    calendar: (
      <>
        <rect x="3" y="5" width="18" height="16" rx="2" />
        <path d="M7 3v4M17 3v4M3 10h18" />
      </>
    ),
    chevron: <path d="m9 6 6 6-6 6" />,
    close: <path d="m6 6 12 12M18 6 6 18" />,
  };
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {paths[name] || paths.box}
    </svg>
  );
}

function Toast({ message }: { message: string }) {
  return (
    <div className="toast">
      <Icon
        name={
          message.toLowerCase().includes("stok") || message.toLowerCase().includes("kurang")
            ? "alert"
            : "check"
        }
        size={19}
      />
      {message}
    </div>
  );
}

function Header({
  title,
  subtitle,
  onBack,
  action,
}: {
  title: string;
  subtitle?: string;
  onBack?: () => void;
  action?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div className="header-row">
        {onBack && (
          <button className="icon-button" onClick={onBack} aria-label="Kembali">
            <Icon name="arrow" />
          </button>
        )}
        <div className="header-copy">
          <h1>{title}</h1>
          {subtitle && <p>{subtitle}</p>}
        </div>
        {action}
      </div>
    </header>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}

function Empty({ title, text }: { title: string; text: string }) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Icon name="check" size={28} />
      </div>
      <strong>{title}</strong>
      <p>{text}</p>
    </div>
  );
}

export default function App() {
  const [role, setRole] = useState<Role | null>(null);
  const [screen, setScreen] = useState<Screen>("home");
  const [products, setProducts] = useState<Product[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [supplierDebts, setSupplierDebts] = useState<api.ApiSupplierDebt[]>([]);
  const [serverAddresses, setServerAddresses] = useState<string[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [adjustments, setAdjustments] = useState<Adjustment[]>([]);
  const [stockIns, setStockIns] = useState<StockInEntry[]>([]);
  const [lowStock, setLowStock] = useState<Product[]>([]);
  const [todayReport, setTodayReport] = useState({ omzet: 0, count: 0 });
  const [restockPick, setRestockPick] = useState<number | null>(null); // barang yang dipilih dari daftar Perlu Restock
  const [cart, setCart] = useState<Record<number, number>>({});
  const [toast, setToast] = useState("");
  const [lastChange, setLastChange] = useState(0);
  const [homeKey, setHomeKey] = useState(0);

  const notify = (message: string) => {
    setToast(message);
    window.clearTimeout(toastTimer); // batalkan timer toast sebelumnya agar pesan baru tidak hilang terlalu cepat
    toastTimer = window.setTimeout(() => setToast(""), 2400);
  };
  const go = (next: Screen) => {
    if (next !== "stock-in") setRestockPick(null);
    setScreen(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const loadProducts = async () => {
    try {
      setProducts((await api.getProducts()).map(fromApi));
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  const loadLowStock = async () => {
    try {
      setLowStock((await api.getLowStock()).map(fromApi));
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  const loadTodayReport = async () => {
    try {
      const report = await api.getDailyReport(today);
      setTodayReport({ omzet: report.omzet, count: report.transaction_count });
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  const loadRestocks = async () => {
    try {
      const list = await api.getRestocks();
      setStockIns(
        list.map((r) => ({
          id: r.id,
          date: r.date,
          product: r.product_name,
          qty: r.qty,
          supplier: r.supplier,
          buy: r.buy_price,
          paid: r.paid === 1,
          due: r.due_date,
        })),
      );
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  const loadExpenses = async () => {
    try {
      setExpenses(await api.getExpenses());
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  const loadCustomers = async () => {
    try {
      setCustomers((await api.getCustomers()).map((c) => ({ id: c.id, name: c.name, entries: c.entries })));
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  const loadAdjustments = async () => {
    try {
      const list = await api.getAdjustments();
      setAdjustments(
        list.map((a) => ({ id: a.id, date: a.date, product: a.product_name, diff: a.diff, reason: a.reason, kind: a.kind })),
      );
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  const loadServerInfo = async () => {
    try {
      setServerAddresses((await api.getServerInfo()).addresses);
    } catch {
      setServerAddresses([]); // tidak penting; kartu "Hubungkan HP" cukup disembunyikan
    }
  };
  const loadSupplierDebts = async () => {
    try {
      setSupplierDebts(await api.getSupplierDebts());
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  // Ambil data terbaru dari server setiap membuka layar yang memakainya.
  useEffect(() => {
    if (!role) return;
    if (["home", "cashier", "products", "stock-in", "stocktake", "waste"].includes(screen)) void loadProducts();
    if (["home", "payment", "debts"].includes(screen)) void loadCustomers(); // kasir juga memakai kasbon
    if (role !== "pemilik") return; // endpoint di bawah ini khusus pemilik
    if (screen === "home") {
      void loadLowStock();
      void loadTodayReport();
      void loadSupplierDebts();
      if (!api.isAndroidApp()) void loadServerInfo(); // di HP kartu "Hubungkan HP" tidak perlu
    }
    if (screen === "restock") void loadLowStock();
    if (screen === "stock-in") void loadRestocks();
    if (screen === "expenses") void loadExpenses();
    if (screen === "stocktake" || screen === "waste") void loadAdjustments();
    if (screen === "supplier-debts") void loadSupplierDebts();
  }, [role, screen]);
  const debtors = customers.filter((customer) => debtTotal(customer) > 0);
  const supplierOpen = supplierDebts.filter((debt) => !debt.paid);

  const nav =
    role === "pemilik"
      ? [
          ["home", "Beranda", "home"],
          ["cashier", "Kasir", "cart"],
          ["products", "Barang", "box"],
          ["debts", "Kasbon", "book"],
          ["reports", "Laporan", "chart"],
        ]
      : [
          ["cashier", "Kasir", "cart"],
          ["debts", "Kasbon", "book"],
        ];

  if (!role)
    return (
      <Login
        onLogin={(user) => {
          setRole(user.role);
          setScreen(user.role === "pemilik" ? "home" : "cashier");
        }}
      />
    );

  const logout = () => {
    void api.logout();
    setRole(null);
    setCart({});
    setProducts([]);
    notify("");
  };

  // Simpan transaksi ke server: tunai (US-3, US-4) atau kasbon / bayar nanti (US-9).
  const saveSale = async (method: "Tunai" | "Kasbon", received: number, customerName?: string) => {
    const items = Object.entries(cart).map(([id, qty]) => ({ product_id: Number(id), qty }));
    try {
      const sale = await api.createSale(
        items,
        received,
        method === "Kasbon" ? { method: "kasbon", customer_name: customerName ?? "" } : undefined,
      );
      setLastChange(sale.change_amount);
      setCart({});
      await loadProducts();
      go("success");
      if (method === "Kasbon") notify(`Masuk buku kasbon ${sale.customer_name}`);
    } catch (e) {
      notify(errorMessage(e));
    }
  };

  return (
    <div className="app-shell" key={homeKey}>
      <main className={`app-content ${screen === "cashier" ? "cashier-content" : ""}`}>
        {screen === "home" && (
          <Home
            omzet={todayReport.omzet}
            count={todayReport.count}
            restock={lowStock.length}
            debtors={debtors.length}
            supplierOpen={supplierOpen.length}
            serverAddresses={serverAddresses}
            go={go}
          />
        )}
        {screen === "cashier" && (
          <Cashier
            products={products}
            cart={cart}
            setCart={setCart}
            notify={notify}
            onPay={() => go("payment")}
          />
        )}
        {screen === "payment" && (
          <Payment
            products={products}
            cart={cart}
            customers={customers}
            onBack={() => go("cashier")}
            notify={notify}
            onSave={saveSale}
          />
        )}
        {screen === "success" && <Success change={lastChange} onNew={() => go("cashier")} />}
        {screen === "products" && (
          <Products products={products} reload={loadProducts} notify={notify} />
        )}
        {screen === "debts" && (
          <Debts customers={customers} reload={loadCustomers} notify={notify} />
        )}
        {screen === "reports" && (
          <Reports notify={notify} />
        )}
        {screen === "stock-in" && (
          <StockIn
            products={products}
            entries={stockIns}
            initialProductId={restockPick ?? undefined}
            onSaved={async () => {
              await Promise.all([loadProducts(), loadRestocks()]);
            }}
            notify={notify}
            onBack={() => go("home")}
          />
        )}
        {screen === "stocktake" && (
          <Stocktake
            products={products}
            adjustments={adjustments}
            reload={async () => {
              await Promise.all([loadProducts(), loadAdjustments()]);
            }}
            notify={notify}
            onBack={() => go("home")}
          />
        )}
        {screen === "waste" && (
          <Waste
            products={products}
            adjustments={adjustments}
            reload={async () => {
              await Promise.all([loadProducts(), loadAdjustments()]);
            }}
            notify={notify}
            onBack={() => go("home")}
          />
        )}
        {screen === "restock" && (
          <Restock
            lows={lowStock}
            onRestock={(id) => {
              setRestockPick(id);
              setScreen("stock-in");
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
            onBack={() => go("home")}
          />
        )}
        {screen === "expenses" && (
          <Expenses
            expenses={expenses}
            reload={loadExpenses}
            notify={notify}
            onBack={() => go("home")}
          />
        )}
        {screen === "history" && (
          <History reloadProducts={loadProducts} notify={notify} onBack={() => go("home")} />
        )}
        {screen === "supplier-debts" && (
          <SupplierDebts
            debts={supplierDebts}
            reload={loadSupplierDebts}
            notify={notify}
            onBack={() => go("home")}
          />
        )}
      </main>
      {![
        "payment",
        "success",
        "stock-in",
        "stocktake",
        "waste",
        "restock",
        "expenses",
        "history",
        "supplier-debts",
      ].includes(screen) && (
        <nav className="bottom-nav">
          {nav.map(([target, label, icon]) => (
            <button
              key={target}
              className={screen === target ? "active" : ""}
              onClick={() => go(target as Screen)}
            >
              <Icon name={icon} size={21} />
              <span>{label}</span>
            </button>
          ))}
          <button onClick={logout}>
            <Icon name="logout" size={21} />
            <span>Keluar</span>
          </button>
        </nav>
      )}
      {toast && <Toast message={toast} />}
    </div>
  );
}

function Login({ onLogin }: { onLogin: (user: api.ApiUser) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    try {
      onLogin(await api.login(username.trim(), password));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="login-wrap">
      <div className="login-top">
        <div className="brand-mark">
          <span>81A</span>
        </div>
        <p className="eyebrow">KIOS 81A</p>
        <h1>
          Warung<span>Ku</span>
        </h1>
        <p>Kasir sederhana untuk warung keluarga</p>
      </div>
      <form className="login-card" onSubmit={submit}>
        <div>
          <h2>Selamat datang</h2>
          <p>Masuk untuk mulai bekerja</p>
        </div>
        <Field label="Nama pengguna">
          <div className="input-with-icon">
            <Icon name="user" />
            <input
              value={username}
              onChange={(e) => {
                setUsername(e.target.value);
                setError("");
              }}
              placeholder="pemilik atau kasir"
            />
          </div>
        </Field>
        <Field label="Password">
          <input
            type="password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              setError("");
            }}
            placeholder="Masukkan password"
          />
        </Field>
        {error && (
          <div className="error-message">
            <Icon name="alert" size={18} />
            {error}
          </div>
        )}
        <button className="primary-button" type="submit" disabled={busy}>
          {busy ? "Memeriksa..." : "Masuk ke WarungKu"}
        </button>
      </form>
      {api.isAndroidApp() && (
        <button type="button" className="link-button" onClick={() => api.changeServer()}>
          Ganti alamat server
        </button>
      )}
    </div>
  );
}

function Home({
  omzet,
  count,
  restock,
  debtors,
  supplierOpen,
  serverAddresses,
  go,
}: {
  omzet: number;
  count: number;
  restock: number;
  debtors: number;
  supplierOpen: number;
  serverAddresses: string[];
  go: (screen: Screen) => void;
}) {
  const menus: [string, string, Screen, string?][] = [
    ["Mulai Kasir", "cart", "cashier"],
    ["Kasbon", "book", "debts", `${debtors} pelanggan`],
    ["Rusak / Pakai Sendiri", "alert", "waste"],
    ["Opname Stok", "clipboard", "stocktake"],
    ["Barang Masuk", "box", "stock-in"],
    ["Pengeluaran", "money", "expenses"],
    ["Riwayat Transaksi", "history", "history"],
    ["Utang Supplier", "wallet", "supplier-debts", `${supplierOpen} tagihan`],
  ];
  return (
    <>
      <div className="home-hero">
        <div>
          <p>Selamat bekerja,</p>
          <h1>Kios 81A</h1>
        </div>
        <div className="shop-badge">81A</div>
      </div>
      <section className="summary-card">
        <p>Omzet hari ini</p>
        <strong>{rupiah(omzet)}</strong>
        <div>
          <span>
            <Icon name="history" size={17} /> {count} transaksi
          </span>
          <span>{shortDate(today)}</span>
        </div>
      </section>
      <button className="restock-card" onClick={() => go("restock")}>
        <span className="restock-icon">
          <Icon name="alert" />
        </span>
        <span>
          <strong>Perlu Restock</strong>
          <small>Stok barang mulai menipis</small>
        </span>
        <b>{restock}</b>
        <Icon name="chevron" />
      </button>
      <section className="home-section">
        <div className="section-title">
          <h2>Mau melakukan apa?</h2>
          <span>Pilih menu</span>
        </div>
        <div className="menu-grid">
          {menus.map(([label, icon, target, note], index) => (
            <button
              className={index === 0 ? "featured" : ""}
              key={label}
              onClick={() => go(target)}
            >
              <span className="menu-icon">
                <Icon name={icon} />
              </span>
              <strong>{label}</strong>
              {note && <small>{note}</small>}
            </button>
          ))}
        </div>
      </section>
      {serverAddresses.length > 0 && (
        <section className="connect-card">
          <strong>Hubungkan HP</strong>
          <span>Di aplikasi WarungKu pada HP, isi alamat server ini:</span>
          {serverAddresses.map((address) => (
            <code key={address}>{address}</code>
          ))}
          <small>HP dan laptop harus memakai WiFi yang sama.</small>
        </section>
      )}
    </>
  );
}

function Cashier({
  products,
  cart,
  setCart,
  notify,
  onPay,
}: {
  products: Product[];
  cart: Record<number, number>;
  setCart: React.Dispatch<React.SetStateAction<Record<number, number>>>;
  notify: (message: string) => void;
  onPay: () => void;
}) {
  const [search, setSearch] = useState("");
  const visible = products.filter(
    (product) => product.active && product.name.toLowerCase().includes(search.toLowerCase()),
  );
  const add = (product: Product) => {
    const current = cart[product.id] || 0;
    if (current >= product.stock) return notify(`Stok ${product.name} hanya ${product.stock}`);
    setCart({ ...cart, [product.id]: current + 1 });
  };
  const reduce = (product: Product) => {
    const next = (cart[product.id] || 0) - 1;
    const copy = { ...cart };
    if (next <= 0) delete copy[product.id];
    else copy[product.id] = next;
    setCart(copy);
  };
  const itemCount = Object.values(cart).reduce((sum, qty) => sum + qty, 0);
  const total = products.reduce((sum, product) => sum + (cart[product.id] || 0) * product.sell, 0);
  return (
    <>
      <Header
        title="Kasir"
        subtitle="Pilih barang yang dibeli"
        action={<div className="mini-logo">81A</div>}
      />
      <div className="search-box">
        <Icon name="search" />
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Cari nama barang..."
        />
        {search && (
          <button onClick={() => setSearch("")}>
            <Icon name="close" size={18} />
          </button>
        )}
      </div>
      {!search && products.some((product) => product.active && product.frequent) && (
        <section className="cashier-section">
          <div className="section-title">
            <h2>Sering dijual</h2>
            <span>Tap untuk tambah</span>
          </div>
          <div className="quick-grid">
            {products
              .filter((product) => product.active && product.frequent)
              .map((product) => {
                const qty = cart[product.id] || 0;
                return (
                  <button
                    key={product.id}
                    className={qty ? "selected" : ""}
                    onClick={() => add(product)}
                    disabled={product.stock === 0}
                  >
                    {qty > 0 && (
                      <b>
                        <Icon name="check" size={13} />
                        {qty}
                      </b>
                    )}
                    <strong>{product.name}</strong>
                    <span>{rupiah(product.sell)}</span>
                    <small>Stok {product.stock}</small>
                  </button>
                );
              })}
          </div>
        </section>
      )}
      <section className="cashier-section all-products">
        <div className="section-title">
          <h2>{search ? "Hasil pencarian" : "Semua barang"}</h2>
          <span>{visible.length} barang</span>
        </div>
        <div className="product-pickers">
          {visible.map((product) => {
            const qty = cart[product.id] || 0;
            return (
              <div className="picker-row" key={product.id}>
                <div>
                  <strong>{product.name}</strong>
                  <span>
                    {rupiah(product.sell)} · Stok {product.stock}
                  </span>
                </div>
                <div className="stepper">
                  {qty > 0 && (
                    <button onClick={() => reduce(product)}>
                      <Icon name="minus" size={19} />
                    </button>
                  )}
                  {qty > 0 && <b>{qty}</b>}
                  <button
                    className="add"
                    onClick={() => add(product)}
                    disabled={product.stock === 0}
                  >
                    <Icon name="plus" size={19} />
                  </button>
                </div>
              </div>
            );
          })}
          {!visible.length && (
            <Empty title="Barang tidak ditemukan" text="Coba cari dengan nama lain." />
          )}
        </div>
      </section>
      {itemCount > 0 && (
        <div className="cart-bar">
          <div>
            <span>{itemCount} barang</span>
            <strong>{rupiah(total)}</strong>
          </div>
          <button onClick={onPay}>
            Bayar <Icon name="chevron" />
          </button>
        </div>
      )}
    </>
  );
}

function Payment({
  products,
  cart,
  customers,
  onBack,
  onSave,
  notify,
}: {
  products: Product[];
  cart: Record<number, number>;
  customers: Customer[];
  onBack: () => void;
  onSave: (method: "Tunai" | "Kasbon", received: number, customer?: string) => void;
  notify: (message: string) => void;
}) {
  const [method, setMethod] = useState<"Tunai" | "Kasbon">("Tunai");
  const [received, setReceived] = useState("");
  const [customer, setCustomer] = useState("");
  const [newName, setNewName] = useState("");
  const lines = products
    .filter((product) => cart[product.id])
    .map((product) => ({ ...product, qty: cart[product.id] }));
  const total = lines.reduce((sum, line) => sum + line.sell * line.qty, 0);
  const cash = Number(received || 0);
  const save = () => {
    if (method === "Tunai" && cash < total) return notify("Uang diterima masih kurang");
    const name = customer === "__new" ? newName.trim() : customer;
    if (method === "Kasbon" && !name) return notify("Pilih nama pelanggan dulu");
    onSave(method, cash, name);
  };
  return (
    <>
      <Header title="Pembayaran" subtitle="Periksa sebelum disimpan" onBack={onBack} />
      <section className="panel receipt">
        <div className="panel-heading">
          <h2>Rincian belanja</h2>
          <span>{lines.reduce((s, l) => s + l.qty, 0)} barang</span>
        </div>
        {lines.map((line) => (
          <div className="receipt-line" key={line.id}>
            <span>{line.qty}×</span>
            <div>
              <strong>{line.name}</strong>
              <small>{rupiah(line.sell)} / buah</small>
            </div>
            <b>{rupiah(line.qty * line.sell)}</b>
          </div>
        ))}
        <div className="total-line">
          <span>Total belanja</span>
          <strong>{rupiah(total)}</strong>
        </div>
      </section>
      <section className="payment-section">
        <h2>Cara bayar</h2>
        <div className="choice-row">
          <button
            className={method === "Tunai" ? "selected" : ""}
            onClick={() => setMethod("Tunai")}
          >
            <Icon name="money" />
            <span>
              <strong>Bayar Tunai</strong>
              <small>Uang cash</small>
            </span>
          </button>
          <button
            className={method === "Kasbon" ? "selected" : ""}
            onClick={() => setMethod("Kasbon")}
          >
            <Icon name="book" />
            <span>
              <strong>Bayar Nanti</strong>
              <small>Masuk kasbon</small>
            </span>
          </button>
        </div>
      </section>
      {method === "Tunai" ? (
        <section className="panel cash-panel">
          <Field label="Uang diterima">
            <div className="money-input">
              <span>Rp</span>
              <input
                inputMode="numeric"
                value={received}
                onChange={(e) => setReceived(e.target.value.replace(/\D/g, ""))}
                placeholder="0"
              />
            </div>
          </Field>
          <div className="cash-shortcuts">
            <button onClick={() => setReceived(String(total))}>Uang pas</button>
            {[10000, 20000, 50000, 100000].map((amount) => (
              <button key={amount} onClick={() => setReceived(String(amount))}>
                {amount.toLocaleString("id-ID")}
              </button>
            ))}
          </div>
          <div className={`change-box ${cash > 0 && cash < total ? "negative" : ""}`}>
            <span>{cash >= total ? "Kembalian" : "Masih kurang"}</span>
            <strong>{rupiah(Math.abs(cash - total))}</strong>
          </div>
        </section>
      ) : (
        <section className="panel">
          <Field label="Nama pelanggan">
            <select value={customer} onChange={(e) => setCustomer(e.target.value)}>
              <option value="">Pilih pelanggan...</option>
              {customers.map((item) => (
                <option value={item.name} key={item.id}>
                  {item.name}
                </option>
              ))}
              <option value="__new">+ Tambah nama baru</option>
            </select>
          </Field>
          {customer === "__new" && (
            <Field label="Nama pelanggan baru">
              <input
                autoFocus
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Contoh: Bu Aminah"
              />
            </Field>
          )}
          <p className="helper">
            <Icon name="book" size={18} />
            Belanja ini akan masuk ke buku kasbon pelanggan.
          </p>
        </section>
      )}
      <div className="bottom-action">
        <button className="primary-button" onClick={save}>
          <Icon name="check" /> Simpan Transaksi
        </button>
      </div>
    </>
  );
}

function Success({ change, onNew }: { change: number; onNew: () => void }) {
  return (
    <div className="success-screen">
      <div className="success-mark">
        <Icon name="check" size={44} />
      </div>
      <p className="eyebrow">SUDAH TERSIMPAN</p>
      <h1>Transaksi Berhasil</h1>
      <p>Stok dan laporan sudah diperbarui.</p>
      {change > 0 && (
        <div className="success-change">
          <span>Kembalian pelanggan</span>
          <strong>{rupiah(change)}</strong>
        </div>
      )}
      <button className="primary-button" onClick={onNew}>
        <Icon name="cart" /> Transaksi Baru
      </button>
    </div>
  );
}

function Products({
  products,
  reload,
  notify,
}: {
  products: Product[];
  reload: () => Promise<void>;
  notify: (message: string) => void;
}) {
  const blank = { name: "", buy: "", sell: "", stock: "", min: "5", unit: "pcs" };
  const [sheet, setSheet] = useState<"add" | number | null>(null); // null = tertutup, "add" = tambah, angka = id barang yang diubah
  const [form, setForm] = useState(blank);
  const [saving, setSaving] = useState(false);
  const editingId = typeof sheet === "number" ? sheet : null;
  const openAdd = () => {
    setForm(blank);
    setSheet("add");
  };
  const openEdit = (product: Product) => {
    setForm({
      name: product.name,
      buy: String(product.buy),
      sell: String(product.sell),
      stock: String(product.stock),
      min: String(product.min),
      unit: product.unit,
    });
    setSheet(product.id);
  };
  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (saving) return;
    if (!form.name.trim() || !form.buy || !form.sell || (!editingId && !form.stock))
      return notify("Semua data barang wajib diisi");
    const common = {
      name: form.name.trim(),
      buy_price: Number(form.buy),
      sell_price: Number(form.sell),
      min_stock: form.min === "" ? 5 : Number(form.min),
      unit: form.unit.trim() || "pcs",
    };
    setSaving(true);
    try {
      if (editingId) await api.updateProduct(editingId, common);
      else await api.createProduct({ ...common, stock: Number(form.stock) });
      await reload();
      setSheet(null);
      notify(editingId ? "Data barang diperbarui" : "Barang baru berhasil ditambahkan");
    } catch (e) {
      notify(errorMessage(e));
    } finally {
      setSaving(false);
    }
  };
  const toggleActive = async (product: Product, active: boolean) => {
    try {
      await api.updateProduct(product.id, { active });
      await reload();
      notify(active ? `${product.name} diaktifkan kembali` : `${product.name} dinonaktifkan`);
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  const number = (key: "buy" | "sell" | "stock" | "min") => ({
    inputMode: "numeric" as const,
    value: form[key],
    onChange: (e: any) => setForm({ ...form, [key]: e.target.value.replace(/\D/g, "") }),
  });
  return (
    <>
      <Header
        title="Daftar Barang"
        subtitle={`${products.filter((p) => p.active).length} barang aktif`}
        action={
          <button className="header-add" onClick={openAdd}>
            <Icon name="plus" /> Tambah
          </button>
        }
      />
      {sheet !== null && (
        <div className="sheet-backdrop">
          <form className="form-sheet" onSubmit={save}>
            <div className="sheet-handle" />
            <div className="sheet-title">
              <div>
                <h2>{editingId ? "Ubah Barang" : "Tambah Barang"}</h2>
                <p>{editingId ? "Perbarui data barang" : "Isi data barang baru"}</p>
              </div>
              <button type="button" onClick={() => setSheet(null)}>
                <Icon name="close" />
              </button>
            </div>
            <Field label="Nama barang">
              <input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Contoh: Sabun mandi"
              />
            </Field>
            <div className="two-fields">
              <Field label="Harga beli">
                <input {...number("buy")} placeholder="Rp 0" />
              </Field>
              <Field label="Harga jual">
                <input {...number("sell")} placeholder="Rp 0" />
              </Field>
            </div>
            <div className="two-fields">
              <Field label={editingId ? "Stok sekarang" : "Stok awal"}>
                <input {...number("stock")} placeholder="0" disabled={editingId !== null} />
              </Field>
              <Field label="Batas minimum">
                <input {...number("min")} />
              </Field>
            </div>
            <Field label="Satuan">
              <input
                value={form.unit}
                onChange={(e) => setForm({ ...form, unit: e.target.value })}
                placeholder="pcs"
              />
            </Field>
            {editingId !== null && (
              <p className="form-hint">Stok berubah lewat menu Barang Masuk, bukan dari sini.</p>
            )}
            <button className="primary-button" type="submit" disabled={saving}>
              {saving ? "Menyimpan..." : "Simpan Barang"}
            </button>
          </form>
        </div>
      )}
      <div className="product-list">
        {products.map((product) => (
          <div className={`product-card ${!product.active ? "inactive" : ""}`} key={product.id}>
            <div className="product-card-top">
              <div className="product-avatar">{product.name.slice(0, 2).toUpperCase()}</div>
              <div>
                <h3>{product.name}</h3>
                <p>
                  Jual <strong>{rupiah(product.sell)}</strong> · Beli {rupiah(product.buy)}
                </p>
              </div>
            </div>
            <div className="stock-row">
              <span>Stok sekarang</span>
              <strong className={product.stock < product.min ? "low" : ""}>
                {product.stock} {product.unit} {product.stock < product.min && "· Menipis"}
              </strong>
            </div>
            <button className="text-button" onClick={() => openEdit(product)}>
              Ubah barang
            </button>
            {product.sold && product.active && (
              <button className="text-button danger" onClick={() => toggleActive(product, false)}>
                Nonaktifkan barang
              </button>
            )}
            {!product.active && (
              <button className="text-button" onClick={() => toggleActive(product, true)}>
                Aktifkan kembali
              </button>
            )}
          </div>
        ))}
      </div>
    </>
  );
}

function StockIn({
  products,
  entries,
  initialProductId,
  onSaved,
  notify,
  onBack,
}: {
  products: Product[];
  entries: StockInEntry[];
  initialProductId?: number;
  onSaved: () => Promise<void>;
  notify: (m: string) => void;
  onBack: () => void;
}) {
  const blank = { productId: "", qty: "", buy: "", supplier: "", date: today, credit: false, due: "" };
  const [form, setForm] = useState({
    ...blank,
    productId: initialProductId ? String(initialProductId) : "",
  });
  const [saving, setSaving] = useState(false);
  // Jika dibuka dari daftar Perlu Restock, isi otomatis harga beli terakhir begitu data barang tersedia.
  useEffect(() => {
    if (form.productId && !form.buy) {
      const p = products.find((x) => x.id === Number(form.productId));
      if (p) setForm((f) => ({ ...f, buy: String(p.buy) }));
    }
  }, [products]);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saving) return;
    const product = products.find((p) => p.id === Number(form.productId));
    if (!product || !form.qty || !form.buy || !form.supplier.trim() || !form.date)
      return notify("Lengkapi semua data barang masuk");
    if (Number(form.qty) < 1) return notify("Jumlah masuk minimal 1");
    if (form.credit && !form.due) return notify("Isi tanggal jatuh tempo untuk barang yang belum dibayar");
    setSaving(true);
    try {
      await api.createRestock({
        product_id: product.id,
        qty: Number(form.qty),
        buy_price: Number(form.buy),
        supplier: form.supplier.trim(),
        date: form.date,
        paid: !form.credit,
        due_date: form.credit ? form.due : undefined,
      });
      await onSaved();
      setForm(blank);
      notify("Barang masuk berhasil disimpan");
    } catch (err) {
      notify(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };
  return (
    <>
      <Header title="Barang Masuk" subtitle="Tambah stok dari supplier" onBack={onBack} />
      <form className="panel page-form" onSubmit={save}>
        <Field label="Pilih barang">
          <select
            value={form.productId}
            onChange={(e) => {
              const p = products.find((x) => x.id === Number(e.target.value));
              setForm({ ...form, productId: e.target.value, buy: p ? String(p.buy) : "" });
            }}
          >
            <option value="">Pilih barang...</option>
            {products
              .filter((p) => p.active)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} — stok {p.stock}
                </option>
              ))}
          </select>
        </Field>
        <div className="two-fields">
          <Field label="Jumlah masuk">
            <input
              inputMode="numeric"
              value={form.qty}
              onChange={(e) => setForm({ ...form, qty: e.target.value.replace(/\D/g, "") })}
              placeholder="0"
            />
          </Field>
          <Field label="Harga beli terbaru">
            <input
              inputMode="numeric"
              value={form.buy}
              onChange={(e) => setForm({ ...form, buy: e.target.value.replace(/\D/g, "") })}
              placeholder="Rp 0"
            />
          </Field>
        </div>
        <Field label="Nama supplier">
          <input
            value={form.supplier}
            onChange={(e) => setForm({ ...form, supplier: e.target.value })}
            placeholder="Contoh: Toko Berkah"
          />
        </Field>
        <Field label="Tanggal">
          <input
            type="date"
            value={form.date}
            onChange={(e) => setForm({ ...form, date: e.target.value })}
          />
        </Field>
        <label className="check-row">
          <input
            type="checkbox"
            checked={form.credit}
            onChange={(e) => setForm({ ...form, credit: e.target.checked })}
          />
          <span>Belum dibayar (utang ke supplier)</span>
        </label>
        {form.credit && (
          <Field label="Tanggal jatuh tempo">
            <input
              type="date"
              value={form.due}
              min={form.date}
              onChange={(e) => setForm({ ...form, due: e.target.value })}
            />
          </Field>
        )}
        <button className="primary-button" disabled={saving}>
          {saving ? "Menyimpan..." : "Simpan Barang Masuk"}
        </button>
      </form>
      <section className="list-section">
        <h2>Riwayat barang masuk</h2>
        {entries.length ? (
          entries.map((entry) => (
            <div className="simple-list" key={entry.id}>
              <div>
                <strong>{entry.product}</strong>
                <span>
                  {shortDate(entry.date)} · {entry.supplier} · beli {rupiah(entry.buy)}
                  {!entry.paid && entry.due ? ` · belum dibayar (jatuh tempo ${shortDate(entry.due)})` : ""}
                </span>
              </div>
              <b>+{entry.qty}</b>
            </div>
          ))
        ) : (
          <Empty title="Belum ada riwayat" text="Barang yang masuk akan tercatat di sini." />
        )}
      </section>
    </>
  );
}

function Debts({
  customers,
  reload,
  notify,
}: {
  customers: Customer[];
  reload: () => Promise<void>;
  notify: (message: string) => void;
}) {
  const [selected, setSelected] = useState<number | null>(null);
  const [payment, setPayment] = useState("");
  const [saving, setSaving] = useState(false);
  const debtors = customers.filter((customer) => debtTotal(customer) > 0);
  const current = customers.find((customer) => customer.id === selected);
  const total = debtors.reduce((sum, customer) => sum + debtTotal(customer), 0);
  const pay = async () => {
    if (!current || Number(payment) <= 0) return notify("Isi jumlah pembayaran");
    if (Number(payment) > debtTotal(current)) return notify("Pembayaran melebihi sisa utang");
    if (saving) return;
    setSaving(true);
    try {
      const updated = await api.payDebt(current.id, Number(payment));
      await reload();
      setPayment("");
      notify("Pembayaran kasbon dicatat");
      if (updated.balance === 0) setSelected(null);
    } catch (e) {
      notify(errorMessage(e));
    } finally {
      setSaving(false);
    }
  };
  if (current)
    return (
      <>
        <Header
          title={current.name}
          subtitle="Catatan utang pelanggan"
          onBack={() => setSelected(null)}
        />
        <section className="debt-total">
          <span>Sisa utang</span>
          <strong>{rupiah(debtTotal(current))}</strong>
        </section>
        <section className="panel">
          <Field label="Jumlah dibayar">
            <div className="money-input">
              <span>Rp</span>
              <input
                inputMode="numeric"
                value={payment}
                onChange={(e) => setPayment(e.target.value.replace(/\D/g, ""))}
                placeholder="0"
              />
            </div>
          </Field>
          <button className="primary-button" onClick={pay} disabled={saving}>
            {saving ? "Menyimpan..." : "Catat Pembayaran"}
          </button>
          <button
            className="secondary-button"
            onClick={() => setPayment(String(debtTotal(current)))}
          >
            Isi pembayaran lunas
          </button>
        </section>
        <section className="list-section">
          <h2>Riwayat catatan</h2>
          {[...current.entries].reverse().map((entry) => (
            <div className="ledger-row" key={entry.id}>
              <span className={entry.kind}>
                <Icon name={entry.kind === "debt" ? "plus" : "minus"} />
              </span>
              <div>
                <strong>{entry.label}</strong>
                <small>{shortDate(entry.date)}</small>
              </div>
              <b className={entry.kind}>
                {entry.kind === "debt" ? "+" : "−"}
                {rupiah(entry.amount)}
              </b>
            </div>
          ))}
        </section>
      </>
    );
  return (
    <>
      <Header title="Buku Kasbon" subtitle="Catatan utang pelanggan" />
      <section className="debt-summary">
        <div>
          <span>Total utang</span>
          <strong>{rupiah(total)}</strong>
        </div>
        <span>{debtors.length} pelanggan</span>
      </section>
      <div className="debt-list">
        {debtors.map((customer) => (
          <button key={customer.id} onClick={() => setSelected(customer.id)}>
            <span className="customer-avatar">{customer.name.charAt(0)}</span>
            <span>
              <strong>{customer.name}</strong>
              <small>Tap untuk lihat catatan</small>
            </span>
            <b>{rupiah(debtTotal(customer))}</b>
            <Icon name="chevron" />
          </button>
        ))}
      </div>
      {!debtors.length && (
        <Empty title="Semua sudah lunas" text="Tidak ada pelanggan yang masih berutang." />
      )}
    </>
  );
}

function Stocktake({
  products,
  adjustments,
  reload,
  notify,
  onBack,
}: {
  products: Product[];
  adjustments: Adjustment[];
  reload: () => Promise<void>;
  notify: (m: string) => void;
  onBack: () => void;
}) {
  const [counts, setCounts] = useState<Record<number, string>>({});
  const [saving, setSaving] = useState(false);
  const save = async () => {
    const items = Object.entries(counts)
      .filter(([, value]) => value !== "")
      .map(([id, value]) => ({ product_id: Number(id), physical: Number(value) }));
    if (!items.length) return notify("Isi stok di rak terlebih dulu");
    if (saving) return;
    setSaving(true);
    try {
      const result = await api.createStocktake(items);
      await reload();
      setCounts({});
      notify(
        result.adjusted.length
          ? "Stok aplikasi sudah disesuaikan"
          : "Stok sudah sama dengan di rak, tidak ada yang diubah",
      );
    } catch (e) {
      notify(errorMessage(e));
    } finally {
      setSaving(false);
    }
  };
  const history = adjustments.filter((a) => a.kind === "opname").slice(0, 8);
  return (
    <>
      <Header title="Opname Stok" subtitle="Cocokkan dengan stok di rak" onBack={onBack} />
      <div className="opname-list">
        {products
          .filter((p) => p.active)
          .map((p) => {
            const physical = counts[p.id];
            const diff =
              physical === undefined || physical === "" ? null : Number(physical) - p.stock;
            return (
              <div className="opname-card" key={p.id}>
                <div>
                  <strong>{p.name}</strong>
                  <span>
                    Stok di aplikasi: <b>{p.stock}</b>
                  </span>
                </div>
                <label>
                  Stok di rak
                  <input
                    inputMode="numeric"
                    value={physical ?? ""}
                    onChange={(e) =>
                      setCounts({ ...counts, [p.id]: e.target.value.replace(/\D/g, "") })
                    }
                    placeholder="—"
                  />
                </label>
                {diff !== null && (
                  <p className={diff < 0 ? "less" : diff > 0 ? "more" : "same"}>
                    {diff === 0 ? "Pas" : `Selisih ${diff > 0 ? "+" : ""}${diff}`}
                  </p>
                )}
              </div>
            );
          })}
      </div>
      <section className="list-section">
        <h2>Riwayat penyesuaian</h2>
        {history.length ? (
          history.map((a) => (
            <div className="simple-list" key={a.id}>
              <div>
                <strong>{a.product}</strong>
                <span>{shortDate(a.date)}</span>
              </div>
              <b className={a.diff < 0 ? "red" : ""}>
                {a.diff > 0 ? "+" : ""}
                {a.diff}
              </b>
            </div>
          ))
        ) : (
          <Empty title="Belum ada penyesuaian" text="Selisih hasil opname akan tercatat di sini." />
        )}
      </section>
      <div className="bottom-action">
        <button className="primary-button" onClick={save} disabled={saving}>
          {saving ? "Menyimpan..." : "Sesuaikan Stok"}
        </button>
      </div>
    </>
  );
}

function Waste({
  products,
  adjustments,
  reload,
  notify,
  onBack,
}: {
  products: Product[];
  adjustments: Adjustment[];
  reload: () => Promise<void>;
  notify: (m: string) => void;
  onBack: () => void;
}) {
  const [productId, setProductId] = useState("");
  const [qty, setQty] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const reasons = ["Rusak", "Kedaluwarsa", "Pakai Sendiri", "Susut"];
  const save = async () => {
    const product = products.find((p) => p.id === Number(productId));
    if (!product || !qty || !reason) return notify("Lengkapi pilihan barang, jumlah, dan alasan");
    if (Number(qty) < 1) return notify("Jumlah minimal 1");
    if (Number(qty) > product.stock) return notify(`Stok ${product.name} hanya ${product.stock}`);
    if (saving) return;
    setSaving(true);
    try {
      await api.createWriteoff({ product_id: product.id, qty: Number(qty), reason });
      await reload();
      setProductId("");
      setQty("");
      setReason("");
      notify("Stok berhasil dikurangi");
    } catch (e) {
      notify(errorMessage(e));
    } finally {
      setSaving(false);
    }
  };
  return (
    <>
      <Header
        title="Rusak / Pakai Sendiri"
        subtitle="Kurangi stok dalam 3 langkah"
        onBack={onBack}
      />
      <section className="panel steps-form">
        <div className="step-label">
          <b>1</b>
          <span>Pilih barang</span>
        </div>
        <select value={productId} onChange={(e) => setProductId(e.target.value)}>
          <option value="">Pilih barang...</option>
          {products
            .filter((p) => p.active)
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} — stok {p.stock}
              </option>
            ))}
        </select>
        <div className="step-label">
          <b>2</b>
          <span>Isi jumlah</span>
        </div>
        <input
          inputMode="numeric"
          value={qty}
          onChange={(e) => setQty(e.target.value.replace(/\D/g, ""))}
          placeholder="Jumlah barang"
        />
        <div className="step-label">
          <b>3</b>
          <span>Pilih alasan</span>
        </div>
        <div className="reason-grid">
          {reasons.map((item) => (
            <button
              className={reason === item ? "selected" : ""}
              onClick={() => setReason(item)}
              key={item}
            >
              {item}
            </button>
          ))}
        </div>
        <button className="primary-button" onClick={save} disabled={saving}>
          {saving ? "Menyimpan..." : "Simpan"}
        </button>
      </section>
      <section className="list-section">
        <h2>Riwayat terakhir</h2>
        {adjustments.length ? (
          adjustments.slice(0, 6).map((a) => (
            <div className="simple-list" key={a.id}>
              <div>
                <strong>{a.product}</strong>
                <span>
                  {a.reason} · {shortDate(a.date)}
                </span>
              </div>
              <b className={a.diff < 0 ? "red" : ""}>
                {a.diff > 0 ? "+" : ""}
                {a.diff}
              </b>
            </div>
          ))
        ) : (
          <Empty title="Belum ada catatan" text="Barang rusak atau dipakai akan tampil di sini." />
        )}
      </section>
    </>
  );
}

function Restock({
  lows,
  onRestock,
  onBack,
}: {
  lows: Product[];
  onRestock: (id: number) => void;
  onBack: () => void;
}) {
  return (
    <>
      <Header
        title="Perlu Restock"
        subtitle={`${lows.length} barang di bawah batas minimum`}
        onBack={onBack}
      />
      <div className="restock-list">
        {lows.map((p) => (
          <div className="restock-item" key={p.id}>
            <div>
              <span className="alert-dot">
                <Icon name="alert" size={19} />
              </span>
              <div>
                <strong>{p.name}</strong>
                <span>Batas minimum {p.min}</span>
              </div>
              <b>Sisa {p.stock}</b>
            </div>
            <button className="secondary-button" onClick={() => onRestock(p.id)}>
              <Icon name="plus" /> Barang Masuk
            </button>
          </div>
        ))}
      </div>
      {!lows.length && <Empty title="Stok aman" text="Semua barang sudah di atas batas minimum." />}
    </>
  );
}

function SupplierDebts({
  debts,
  reload,
  notify,
  onBack,
}: {
  debts: api.ApiSupplierDebt[];
  reload: () => Promise<void>;
  notify: (m: string) => void;
  onBack: () => void;
}) {
  const [busy, setBusy] = useState<number | null>(null);
  const open = debts.filter((d) => !d.paid);
  const done = debts.filter((d) => d.paid);
  const total = open.reduce((sum, d) => sum + d.total, 0);
  const pay = async (debt: api.ApiSupplierDebt) => {
    setBusy(debt.id);
    try {
      await api.paySupplierDebt(debt.id);
      await reload();
      notify(`Tagihan ${debt.supplier} ditandai lunas`);
    } catch (e) {
      notify(errorMessage(e));
    } finally {
      setBusy(null);
    }
  };
  return (
    <>
      <Header title="Utang Supplier" subtitle="Tagihan barang yang belum dibayar" onBack={onBack} />
      <section className="debt-summary">
        <div>
          <span>Total belum dibayar</span>
          <strong>{rupiah(total)}</strong>
        </div>
        <span>{open.length} tagihan</span>
      </section>
      <section className="list-section">
        <h2>Belum dibayar</h2>
        {open.map((debt) => (
          <div className="supplier-debt" key={debt.id}>
            <div className="supplier-debt-top">
              <div>
                <strong>{debt.supplier}</strong>
                <small>
                  {debt.qty} × {debt.product_name} · {rupiah(debt.buy_price)}
                </small>
              </div>
              <b>{rupiah(debt.total)}</b>
            </div>
            <div className="supplier-debt-meta">
              <span className={`status-chip ${debt.status === "Jatuh tempo" ? "late" : "open"}`}>
                {debt.status}
              </span>
              <small>Jatuh tempo {shortDate(debt.due_date)}</small>
            </div>
            <button className="secondary-button" disabled={busy === debt.id} onClick={() => pay(debt)}>
              <Icon name="check" /> Tandai Lunas
            </button>
          </div>
        ))}
        {!open.length && <Empty title="Tidak ada utang" text="Semua tagihan supplier sudah lunas." />}
      </section>
      {done.length > 0 && (
        <section className="list-section">
          <h2>Sudah lunas</h2>
          {done.map((debt) => (
            <div className="supplier-debt paid" key={debt.id}>
              <div className="supplier-debt-top">
                <div>
                  <strong>{debt.supplier}</strong>
                  <small>
                    {debt.qty} × {debt.product_name}
                    {debt.paid_date ? ` · lunas ${shortDate(debt.paid_date)}` : ""}
                  </small>
                </div>
                <b>{rupiah(debt.total)}</b>
              </div>
              <span className="status-chip paid">Lunas</span>
            </div>
          ))}
        </section>
      )}
    </>
  );
}

function Expenses({
  expenses,
  reload,
  notify,
  onBack,
}: {
  expenses: Expense[];
  reload: () => Promise<void>;
  notify: (m: string) => void;
  onBack: () => void;
}) {
  const blank = { category: api.EXPENSE_CATEGORIES[0], amount: "", date: today, note: "" };
  const [form, setForm] = useState(blank);
  const [editing, setEditing] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saving) return;
    if (!form.amount || Number(form.amount) < 1 || !form.date)
      return notify("Nominal dan tanggal wajib diisi");
    setSaving(true);
    try {
      const body = { category: form.category, amount: Number(form.amount), date: form.date, note: form.note.trim() };
      if (editing) await api.updateExpense(editing, body);
      else await api.createExpense(body);
      await reload();
      notify(editing ? "Pengeluaran diperbarui" : "Pengeluaran disimpan");
      setForm(blank);
      setEditing(null);
    } catch (err) {
      notify(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };
  const remove = async (expense: Expense) => {
    try {
      await api.deleteExpense(expense.id);
      await reload();
      if (editing === expense.id) {
        setEditing(null);
        setForm(blank);
      }
      notify("Pengeluaran dihapus");
    } catch (err) {
      notify(errorMessage(err));
    }
  };
  return (
    <>
      <Header title="Pengeluaran" subtitle="Catat biaya warung" onBack={onBack} />
      <form className="panel page-form" onSubmit={save}>
        <Field label="Kategori">
          <select
            value={form.category}
            onChange={(e) => setForm({ ...form, category: e.target.value })}
          >
            {api.EXPENSE_CATEGORIES.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </Field>
        <Field label="Nominal">
          <div className="money-input">
            <span>Rp</span>
            <input
              inputMode="numeric"
              value={form.amount}
              onChange={(e) => setForm({ ...form, amount: e.target.value.replace(/\D/g, "") })}
              placeholder="0"
            />
          </div>
        </Field>
        <Field label="Tanggal">
          <input
            type="date"
            value={form.date}
            onChange={(e) => setForm({ ...form, date: e.target.value })}
          />
        </Field>
        <Field label="Catatan">
          <input
            value={form.note}
            onChange={(e) => setForm({ ...form, note: e.target.value })}
            placeholder="Boleh dikosongkan"
          />
        </Field>
        <button className="primary-button" disabled={saving}>
          {saving ? "Menyimpan..." : editing ? "Simpan Perubahan" : "Simpan Pengeluaran"}
        </button>
      </form>
      <section className="list-section">
        <div className="section-title">
          <h2>Daftar pengeluaran</h2>
          <strong>{rupiah(expenses.reduce((s, x) => s + x.amount, 0))}</strong>
        </div>
        {expenses.map((expense) => (
          <div className="expense-row" key={expense.id}>
            <span className="expense-icon">
              <Icon name="money" />
            </span>
            <div>
              <strong>{expense.category}</strong>
              <small>
                {shortDate(expense.date)}
                {expense.note ? ` · ${expense.note}` : ""}
              </small>
            </div>
            <b>{rupiah(expense.amount)}</b>
            <div className="row-actions">
              <button
                onClick={() => {
                  setEditing(expense.id);
                  setForm({
                    category: expense.category,
                    amount: String(expense.amount),
                    date: expense.date,
                    note: expense.note,
                  });
                  window.scrollTo(0, 0);
                }}
              >
                <Icon name="edit" size={18} />
              </button>
              <button onClick={() => remove(expense)}>
                <Icon name="trash" size={18} />
              </button>
            </div>
          </div>
        ))}
        {!expenses.length && (
          <Empty title="Belum ada pengeluaran" text="Pengeluaran yang dicatat akan tampil di sini." />
        )}
      </section>
    </>
  );
}

function History({
  reloadProducts,
  notify,
  onBack,
}: {
  reloadProducts: () => Promise<void>;
  notify: (m: string) => void;
  onBack: () => void;
}) {
  const [date, setDate] = useState(today);
  const [list, setList] = useState<Transaction[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const load = async (day: string) => {
    try {
      setList((await api.getSales(day)).map(fromSale));
      setLoaded(true);
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  useEffect(() => {
    setLoaded(false);
    void load(date);
  }, [date]);
  const current = list.find((t) => t.id === selected);
  const cancel = async () => {
    if (!current || !reason.trim()) return notify("Alasan pembatalan wajib diisi");
    if (saving) return;
    setSaving(true);
    try {
      await api.cancelSale(current.id, reason.trim());
      await Promise.all([load(date), reloadProducts()]);
      setSelected(null);
      setReason("");
      notify(current.method === "Kasbon" ? "Transaksi dibatalkan, stok dan kasbon dikembalikan" : "Transaksi dibatalkan, stok dikembalikan");
    } catch (e) {
      notify(errorMessage(e));
    } finally {
      setSaving(false);
    }
  };
  if (current)
    return (
      <>
        <Header
          title={`Transaksi #${current.id}`}
          subtitle={`${shortDate(current.date)} · ${current.time}`}
          onBack={() => setSelected(null)}
        />
        <section className={`panel receipt ${current.cancelled ? "cancelled" : ""}`}>
          {current.cancelled && <div className="cancel-badge">DIBATALKAN</div>}
          {current.lines.map((l) => (
            <div className="receipt-line" key={l.productId}>
              <span>{l.qty}×</span>
              <div>
                <strong>{l.name}</strong>
                <small>{rupiah(l.sell)} / buah</small>
              </div>
              <b>{rupiah(l.qty * l.sell)}</b>
            </div>
          ))}
          <div className="total-line">
            <span>
              Total · {current.method}
              {current.customer ? ` · ${current.customer}` : ""}
            </span>
            <strong>{rupiah(current.total)}</strong>
          </div>
        </section>
        {!current.cancelled && (
          <section className="panel">
            <Field label="Alasan pembatalan (wajib)">
              <textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Contoh: Salah memasukkan jumlah"
              />
            </Field>
            <button className="danger-button" onClick={cancel} disabled={saving}>
              {saving ? "Memproses..." : "Batalkan Transaksi"}
            </button>
          </section>
        )}
        {current.cancelled && <p className="cancel-reason">Alasan: {current.cancelReason}</p>}
      </>
    );
  return (
    <>
      <Header title="Riwayat Transaksi" subtitle="Lihat dan periksa transaksi" onBack={onBack} />
      <div className="date-filter">
        <Icon name="calendar" />
        <input
          type="date"
          value={date}
          max={today}
          onChange={(e) => e.target.value && setDate(e.target.value)}
        />
      </div>
      <div className="transaction-list">
        {list.map((t) => (
          <button
            key={t.id}
            onClick={() => setSelected(t.id)}
            className={t.cancelled ? "cancelled" : ""}
          >
            <span className="transaction-time">{t.time}</span>
            <span>
              <strong>Transaksi #{t.id}</strong>
              <small>
                {t.lines.reduce((s, l) => s + l.qty, 0)} barang · {t.method}
                {t.customer ? ` · ${t.customer}` : ""}
              </small>
            </span>
            <b>{rupiah(t.total)}</b>
            <Icon name="chevron" />
          </button>
        ))}
      </div>
      {loaded && !list.length && (
        <Empty title="Belum ada transaksi" text="Tidak ada transaksi pada tanggal ini." />
      )}
    </>
  );
}

function Reports({ notify }: { notify: (m: string) => void }) {
  const [tab, setTab] = useState<"daily" | "profit">("daily");
  const [date, setDate] = useState(today); // tanggal laporan harian
  const [period, setPeriod] = useState<"week" | "month">("week");
  const [refDate, setRefDate] = useState(today); // tanggal acuan periode laba rugi
  const [daily, setDaily] = useState<api.ApiDailyReport | null>(null);
  const [profit, setProfit] = useState<api.ApiProfitReport | null>(null);
  const [downloading, setDownloading] = useState(false);
  useEffect(() => {
    let cancelled = false;
    setDaily(null);
    api
      .getDailyReport(date)
      .then((report) => {
        if (!cancelled) setDaily(report);
      })
      .catch((e) => {
        if (!cancelled) notify(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, [date]);
  useEffect(() => {
    let cancelled = false;
    setProfit(null);
    api
      .getProfitReport(period, refDate)
      .then((report) => {
        if (!cancelled) setProfit(report);
      })
      .catch((e) => {
        if (!cancelled) notify(errorMessage(e));
      });
    return () => {
      cancelled = true;
    };
  }, [period, refDate]);
  const download = async (format: "pdf" | "xlsx") => {
    if (downloading) return;
    setDownloading(true);
    try {
      if (tab === "daily") await api.downloadReport("sales", format, { date });
      else await api.downloadReport("profit", format, { date: refDate, period });
      notify(format === "pdf" ? "Laporan PDF diunduh" : "Laporan Excel diunduh");
    } catch (e) {
      notify(errorMessage(e));
    } finally {
      setDownloading(false);
    }
  };
  const net = profit?.profit ?? 0;
  return (
    <>
      <Header title="Laporan" subtitle="Ringkasan usaha Kios 81A" />
      <div className="tabs">
        <button className={tab === "daily" ? "active" : ""} onClick={() => setTab("daily")}>
          Harian
        </button>
        <button className={tab === "profit" ? "active" : ""} onClick={() => setTab("profit")}>
          Laba Rugi
        </button>
      </div>
      {tab === "daily" ? (
        <>
          <div className="panel page-form">
            <Field label="Tanggal laporan">
              <input
                type="date"
                value={date}
                max={today}
                onChange={(e) => e.target.value && setDate(e.target.value)}
              />
            </Field>
          </div>
          <section className="report-hero">
            <span>{date === today ? "Omzet hari ini" : `Omzet ${shortDate(date)}`}</span>
            <strong>{rupiah(daily?.omzet ?? 0)}</strong>
            <p>
              <Icon name="history" size={18} /> {daily?.transaction_count ?? 0} transaksi berhasil
            </p>
          </section>
          <section className="panel">
            <h2>Produk terlaris</h2>
            {daily && daily.top_products.length === 0 && (
              <Empty title="Belum ada penjualan" text="Tidak ada transaksi pada tanggal ini." />
            )}
            {daily?.top_products.map((item, i) => (
              <div className="rank-row" key={item.name}>
                <b>{i + 1}</b>
                <span>{item.name}</span>
                <strong>{item.qty} terjual</strong>
              </div>
            ))}
          </section>
        </>
      ) : (
        <>
          <div className="period-toggle">
            <button className={period === "week" ? "active" : ""} onClick={() => setPeriod("week")}>
              Mingguan
            </button>
            <button className={period === "month" ? "active" : ""} onClick={() => setPeriod("month")}>
              Bulanan
            </button>
          </div>
          <div className="panel page-form">
            <Field label="Tanggal dalam periode">
              <input
                type="date"
                value={refDate}
                onChange={(e) => e.target.value && setRefDate(e.target.value)}
              />
            </Field>
          </div>
          <section className={`profit-card ${net < 0 ? "loss" : ""}`}>
            <span>{net >= 0 ? "Keuntungan bersih" : "Kerugian"}</span>
            <strong>{rupiah(Math.abs(net))}</strong>
            <small>
              {profit
                ? `${period === "week" ? "Mingguan" : "Bulanan"} · ${shortDate(profit.start)} – ${shortDate(profit.end)}`
                : "Memuat..."}
            </small>
          </section>
          <section className="panel breakdown">
            <div>
              <span>Penjualan</span>
              <strong>{rupiah(profit?.sales ?? 0)}</strong>
            </div>
            <div>
              <span>Modal barang terjual</span>
              <strong>− {rupiah(profit?.cost ?? 0)}</strong>
            </div>
            <div>
              <span>Pengeluaran</span>
              <strong>− {rupiah(profit?.expenses ?? 0)}</strong>
            </div>
            <div>
              <span>Hasil akhir</span>
              <strong className={net < 0 ? "red" : "green"}>{rupiah(net)}</strong>
            </div>
          </section>
        </>
      )}
      <button className="download-button" disabled={downloading} onClick={() => download("pdf")}>
        <Icon name="clipboard" /> Unduh PDF
      </button>
      <button className="download-button" disabled={downloading} onClick={() => download("xlsx")}>
        <Icon name="clipboard" /> Unduh Excel
      </button>
    </>
  );
}
