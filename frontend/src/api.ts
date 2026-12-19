// Penghubung antara tampilan (React) dan backend WarungKu (backend/server.py).
// Semua panggilan ke server lewat file ini. Alamatnya relatif ("/api/..."), jadi:
//  - saat pengembangan, vite.config.ts meneruskannya ke backend di port 8000
//  - saat dibuild dan disajikan oleh server.py, alamatnya sudah sama.

export type Role = "pemilik" | "kasir";
export type ApiUser = { id: number; username: string; name: string; role: Role };
export type ApiProduct = {
  id: number;
  name: string;
  buy_price?: number; // tidak dikirim server untuk kasir
  sell_price: number;
  unit: string;
  stock: number;
  active: boolean;
  min_stock: number; // batas minimum stok (US-7)
};
export type ApiSale = {
  id: number;
  created_at: string;
  cashier_name: string;
  total: number;
  paid: number;
  change_amount: number;
  items: { product_id: number; name: string; qty: number; sell_price: number }[];
};
export type ApiRestock = {
  id: number;
  product_id: number;
  product_name: string;
  qty: number;
  buy_price: number;
  supplier: string;
  date: string;
  paid: number; // 1 = sudah dibayar, 0 = belum (utang supplier)
  due_date: string | null;
};
export type ApiSaleFull = ApiSale & {
  method: "Tunai" | "Kasbon";
  customer_name: string | null;
  status: "sah" | "batal";
  cancel_reason: string | null;
};
export type ApiCustomer = {
  id: number;
  name: string;
  balance: number;
  entries: { id: number; date: string; label: string; amount: number; kind: "debt" | "payment" }[];
};
export type ApiAdjustment = {
  id: number;
  product_id: number;
  product_name: string;
  kind: "opname" | "rusak";
  before_qty: number;
  after_qty: number;
  diff: number;
  reason: string;
  date: string;
};
export type ApiSupplierDebt = {
  id: number;
  product_name: string;
  qty: number;
  buy_price: number;
  supplier: string;
  date: string;
  due_date: string;
  paid: boolean;
  paid_date: string | null;
  total: number;
  status: "Belum dibayar" | "Jatuh tempo" | "Lunas";
};
export type ApiProfitReport = {
  period: "week" | "month";
  start: string;
  end: string;
  sales: number;
  cost: number;
  expenses: number;
  profit: number;
};
export type ApiExpense = { id: number; category: string; amount: number; date: string; note: string };
export type ApiDailyReport = {
  date: string;
  omzet: number;
  transaction_count: number;
  top_products: { name: string; qty: number }[];
};

// 4 kategori baku pengeluaran (disepakati di Sprint Review 1). Harus sama dengan EXPENSE_CATEGORIES di server.py.
export const EXPENSE_CATEGORIES = ["Listrik/Air", "Plastik/Kemasan", "Gaji", "Operasional Lainnya"];

// ---- Aplikasi HP (APK): WebView di dalam APK menyediakan objek "WarungKuAndroid".
type AndroidBridge = { saveFile(name: string, mime: string, base64: string): void; changeServer(): void };
const androidBridge = (): AndroidBridge | undefined => (window as any).WarungKuAndroid;
export const isAndroidApp = () => !!androidBridge();
export const changeServer = () => androidBridge()?.changeServer();

let token: string | null = null;

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch("/api" + path, {
      method,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: "Bearer " + token } : {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("Tidak bisa terhubung ke server. Pastikan backend sudah dijalankan.");
  }
  let data: any = null;
  try {
    data = await res.json();
  } catch {
    // respons bukan JSON
  }
  if (!res.ok) throw new Error((data && data.error) || `Terjadi kesalahan (${res.status})`);
  return data as T;
}

export async function login(username: string, password: string): Promise<ApiUser> {
  const data = await request<{ token: string; user: ApiUser }>("/login", "POST", {
    username,
    password,
  });
  token = data.token;
  return data.user;
}

export async function logout(): Promise<void> {
  try {
    await request("/logout", "POST");
  } catch {
    // tetap keluar walau server tidak merespons
  }
  token = null;
}

// ---- Barang (US-2, US-7)
export const getProducts = () => request<ApiProduct[]>("/products");

type ProductBody = {
  name: string;
  buy_price: number;
  sell_price: number;
  unit?: string;
  min_stock?: number;
};
export const createProduct = (body: ProductBody & { stock: number }) =>
  request<ApiProduct>("/products", "POST", body);

export const updateProduct = (
  id: number,
  body: Partial<ProductBody> & { active?: boolean },
) => request<ApiProduct>("/products/" + id, "PUT", body);

// Daftar "Perlu Restock": barang aktif yang stoknya di bawah batas minimum (US-7)
export const getLowStock = () => request<ApiProduct[]>("/low-stock");

// ---- Penjualan (US-3, US-4)
// Tunai: kirim uang bayar. Kasbon (US-9): kirim method "kasbon" dan nama pelanggan.
export const createSale = (
  items: { product_id: number; qty: number }[],
  paid: number,
  kasbon?: { method: "kasbon"; customer_name: string },
) => request<ApiSaleFull>("/sales", "POST", { items, paid, ...kasbon });

// ---- Kasbon (US-9)
export const getCustomers = () => request<ApiCustomer[]>("/customers");
export const payDebt = (id: number, amount: number) =>
  request<ApiCustomer>(`/customers/${id}/payments`, "POST", { amount });

// ---- Riwayat dan pembatalan transaksi (US-11)
export const getSales = (date: string) => request<ApiSaleFull[]>("/sales?date=" + encodeURIComponent(date));
export const cancelSale = (id: number, reason: string) =>
  request<ApiSaleFull>(`/sales/${id}/cancel`, "POST", { reason });

// ---- Opname stok dan barang rusak / dipakai sendiri (US-12)
export const createStocktake = (items: { product_id: number; physical: number }[]) =>
  request<{ adjusted: ApiAdjustment[]; unchanged: number }>("/stocktakes", "POST", { items });
export const createWriteoff = (body: { product_id: number; qty: number; reason: string }) =>
  request<ApiAdjustment>("/writeoffs", "POST", body);
export const getAdjustments = () => request<ApiAdjustment[]>("/adjustments");

// ---- Utang supplier (US-13)
export const getSupplierDebts = () => request<ApiSupplierDebt[]>("/supplier-debts");
export const paySupplierDebt = (id: number) => request<ApiSupplierDebt>(`/restocks/${id}/pay`, "POST", {});

// ---- Barang masuk dari supplier (US-5)
export const createRestock = (body: {
  product_id: number;
  qty: number;
  buy_price: number;
  supplier: string;
  date: string;
  paid?: boolean; // false = belum dibayar (utang supplier), wajib due_date
  due_date?: string;
}) => request<ApiRestock>("/restocks", "POST", body);
export const getRestocks = () => request<ApiRestock[]>("/restocks");

// ---- Pengeluaran (US-6)
type ExpenseBody = { category: string; amount: number; date: string; note: string };
export const getExpenses = () => request<ApiExpense[]>("/expenses");
export const createExpense = (body: ExpenseBody) => request<ApiExpense>("/expenses", "POST", body);
export const updateExpense = (id: number, body: ExpenseBody) =>
  request<ApiExpense>("/expenses/" + id, "PUT", body);
export const deleteExpense = (id: number) => request<{ ok: boolean }>("/expenses/" + id, "DELETE");

// ---- Laporan omzet harian (US-8)
export const getDailyReport = (date: string) =>
  request<ApiDailyReport>("/reports/daily?date=" + encodeURIComponent(date));

// ---- Laba rugi per minggu / bulan (US-10) dan unduh laporan (US-14)
export const getProfitReport = (period: "week" | "month", date: string) =>
  request<ApiProfitReport>(`/reports/profit?period=${period}&date=${encodeURIComponent(date)}`);

export async function downloadReport(
  type: "sales" | "profit",
  format: "pdf" | "xlsx",
  params: { date: string; period?: "week" | "month" },
): Promise<void> {
  const qs = new URLSearchParams({ type, format, date: params.date });
  if (params.period) qs.set("period", params.period);
  let res: Response;
  try {
    res = await fetch("/api/reports/export?" + qs, {
      headers: token ? { Authorization: "Bearer " + token } : {},
    });
  } catch {
    throw new Error("Tidak bisa terhubung ke server. Pastikan backend sudah dijalankan.");
  }
  if (!res.ok) {
    let message = `Terjadi kesalahan (${res.status})`;
    try {
      message = (await res.json()).error || message;
    } catch {
      // bukan JSON
    }
    throw new Error(message);
  }
  const blob = await res.blob();
  const name = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || `laporan.${format}`;
  const bridge = androidBridge();
  if (bridge) {
    // WebView Android tidak bisa mengunduh dari blob, jadi file diserahkan ke aplikasi untuk disimpan di folder Download.
    const base64 = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
      reader.onerror = () => reject(new Error("Gagal membaca file laporan"));
      reader.readAsDataURL(blob);
    });
    bridge.saveFile(name, blob.type || "application/octet-stream", base64);
    return;
  }
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ---- Alamat laptop untuk menghubungkan HP (hanya pemilik)
export const getServerInfo = () => request<{ port: number; addresses: string[] }>("/server-info");
