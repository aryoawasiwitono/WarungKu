#!/usr/bin/env python3
"""WarungKu - backend final (US-1 sampai US-14).
Hanya memakai library standar Python. Jalankan: python server.py
"""
import hashlib, io, json, mimetypes, os, re, secrets, socket, sqlite3, traceback, zipfile
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from xml.sax.saxutils import escape as xml_escape

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("WARUNGKU_DB", os.path.join(BASE, "warungku.db"))
def default_index():  # tampilan Figma hasil build (frontend/dist) jika ada, jika tidak tampilan lama (app/)
    for rel in (("..", "frontend", "dist", "index.html"), ("..", "app", "index.html")):
        if os.path.exists(os.path.join(BASE, *rel)): return os.path.join(BASE, *rel)
    return os.path.join(BASE, "..", "app", "index.html")
INDEX = os.environ.get("WARUNGKU_INDEX", default_index())  # diubah oleh pembungkus desktop
WEB_DIR = os.path.dirname(os.path.abspath(INDEX))  # folder tampilan: index.html + assets/ hasil build
# Tipe file ditetapkan sendiri: di Windows, tipe .js dari registri kadang salah dan browser menolak menjalankan skripnya.
MIME = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".html": "text/html", ".json": "application/json",
        ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".ico": "image/x-icon", ".woff": "font/woff",
        ".woff2": "font/woff2", ".map": "application/json", ".webp": "image/webp"}
SESSION_HOURS = 12
WIB = timezone(timedelta(hours=7))  # tanggal/jam transaksi dan laporan selalu WIB, apa pun zona waktu laptop (BLK-S2-03)
EXPENSE_CATEGORIES = ("Listrik/Air", "Plastik/Kemasan", "Gaji", "Operasional Lainnya")  # 4 kategori baku (US-6)

SERVER_PORT = 8000  # diisi ulang oleh make_server dengan port yang benar-benar dipakai
APP_VERSION = "1.0.0"

def lan_ips():  # alamat laptop di jaringan WiFi/LAN, untuk menghubungkan HP
    found = []
    try:  # alamat utama yang dipakai keluar jaringan (tidak ada data yang dikirim)
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); sk.connect(("10.255.255.255", 1)); found.append(sk.getsockname()[0]); sk.close()
    except OSError: pass
    try: found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError: pass
    out = []
    for ip in found:
        if ip and not ip.startswith(("127.", "169.254.", "0.")) and ip not in out: out.append(ip)
    return out

def now_wib(): return datetime.now(WIB).replace(tzinfo=None)
def today_wib(): return now_wib().date().isoformat()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('pemilik','kasir')), salt TEXT NOT NULL, pw_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  buy_price INTEGER NOT NULL CHECK(buy_price>=0), sell_price INTEGER NOT NULL CHECK(sell_price>=0),
  unit TEXT NOT NULL DEFAULT 'pcs', stock INTEGER NOT NULL DEFAULT 0 CHECK(stock>=0), active INTEGER NOT NULL DEFAULT 1, min_stock INTEGER NOT NULL DEFAULT 5);
CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, cashier_id INTEGER NOT NULL,
  cashier_name TEXT NOT NULL, total INTEGER NOT NULL, paid INTEGER NOT NULL, change_amount INTEGER NOT NULL,
  method TEXT NOT NULL DEFAULT 'Tunai', customer_id INTEGER, status TEXT NOT NULL DEFAULT 'sah',
  cancel_reason TEXT, cancelled_at TEXT, cancelled_by TEXT);
CREATE TABLE IF NOT EXISTS transaction_items(id INTEGER PRIMARY KEY, transaction_id INTEGER NOT NULL, product_id INTEGER NOT NULL,
  name TEXT NOT NULL, qty INTEGER NOT NULL, buy_price INTEGER NOT NULL, sell_price INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS restocks(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL, product_name TEXT NOT NULL,
  qty INTEGER NOT NULL CHECK(qty>0), buy_price INTEGER NOT NULL CHECK(buy_price>=0), supplier TEXT NOT NULL,
  date TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL,
  paid INTEGER NOT NULL DEFAULT 1, due_date TEXT, paid_date TEXT);
CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, category TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
  date TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS debt_entries(id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('debt','payment')), amount INTEGER NOT NULL CHECK(amount>0), date TEXT NOT NULL,
  label TEXT NOT NULL, transaction_id INTEGER, voided INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stock_adjustments(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL, product_name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('opname','rusak')), before_qty INTEGER NOT NULL, after_qty INTEGER NOT NULL, diff INTEGER NOT NULL,
  reason TEXT NOT NULL, date TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
"""

# Kolom yang ditambahkan sejak Sprint 1. Dipakai untuk memigrasi database lama tanpa menghapus datanya.
MIGRATIONS = {
    "products": {"min_stock": "INTEGER NOT NULL DEFAULT 5"},
    "transactions": {"method": "TEXT NOT NULL DEFAULT 'Tunai'", "customer_id": "INTEGER", "status": "TEXT NOT NULL DEFAULT 'sah'",
                     "cancel_reason": "TEXT", "cancelled_at": "TEXT", "cancelled_by": "TEXT"},
    "restocks": {"paid": "INTEGER NOT NULL DEFAULT 1", "due_date": "TEXT", "paid_date": "TEXT"},
}

class Download:  # hasil endpoint berupa file (PDF/Excel), bukan JSON
    def __init__(self, data, ctype, filename): self.data, self.ctype, self.filename = data, ctype, filename

class ApiError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg); self.code, self.msg = code, msg

def db():
    c = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    c.row_factory = sqlite3.Row
    return c

def hash_pw(pw, salt_hex):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt_hex), 120_000).hex()

def add_user(c, username, name, role, pw):
    salt = secrets.token_hex(16)
    c.execute("INSERT INTO users(username,name,role,salt,pw_hash) VALUES(?,?,?,?,?)", (username, name, role, salt, hash_pw(pw, salt)))

def init_db():
    c = db(); c.executescript(SCHEMA)
    for table, cols in MIGRATIONS.items():  # migrasi database lama: tambah kolom yang belum ada
        have = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
        for col, ddl in cols.items():
            if col not in have: c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
    if c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:  # akun awal (US-1), GANTI password sebelum dipakai sungguhan
        add_user(c, "pemilik", "Pemilik Kios", "pemilik", "pemilik123")
        add_user(c, "kasir", "Kasir", "kasir", "kasir123")
    c.close()

def to_int(v, label):
    if isinstance(v, bool) or v is None or (isinstance(v, str) and not re.fullmatch(r"\d+", v.strip())) or not isinstance(v, (int, str)):
        raise ApiError(400, f"{label} wajib diisi berupa angka 0 atau lebih")
    n = int(v)
    if n < 0: raise ApiError(400, f"{label} tidak boleh negatif")
    return n

def to_date(v, label="Tanggal"):
    s = str(v).strip() if v is not None else ""
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s): raise ValueError
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError: raise ApiError(400, f"{label} tidak valid (format TTTT-BB-HH)")
    return s

def pub_product(r, role):
    d = dict(r); d["active"] = bool(d["active"])
    if role != "pemilik": d.pop("buy_price")  # harga beli rahasia pemilik
    return d

# ---------- handler endpoint: (conn, user, params, query, body) -> (kode, data) ----------
def login(c, u, p, q, b):  # US-1
    row = c.execute("SELECT * FROM users WHERE username=?", (str(b.get("username", "")).strip(),)).fetchone()
    ok = row and secrets.compare_digest(hash_pw(str(b.get("password", "")), row["salt"]), row["pw_hash"])
    if not ok: raise ApiError(401, "Username atau password salah")
    token = secrets.token_urlsafe(32)
    exp = (datetime.now() + timedelta(hours=SESSION_HOURS)).isoformat()
    c.execute("INSERT INTO sessions VALUES(?,?,?)", (token, row["id"], exp))
    return 200, {"token": token, "user": {"id": row["id"], "username": row["username"], "name": row["name"], "role": row["role"]}}

def logout(c, u, p, q, b):
    c.execute("DELETE FROM sessions WHERE token=?", (u["token"],)); return 200, {"ok": True}

def me(c, u, p, q, b): return 200, {k: u[k] for k in ("id", "username", "name", "role")}

def reports(c, u, p, q, b): return 200, {"message": "Laporan harian: GET /api/reports/daily?date=TTTT-BB-HH"}  # akses khusus pemilik (US-1)

def list_products(c, u, p, q, b):  # US-2
    sql, args = "SELECT * FROM products WHERE 1=1", []
    if u["role"] != "pemilik": sql += " AND active=1"
    term = (q.get("q") or [""])[0].strip()
    if term: sql += " AND name LIKE ?"; args.append(f"%{term}%")
    rows = c.execute(sql + " ORDER BY name COLLATE NOCASE", args).fetchall()
    return 200, [pub_product(r, u["role"]) for r in rows]

def create_product(c, u, p, q, b):
    name = str(b.get("name") or "").strip()
    if not name: raise ApiError(400, "Nama barang wajib diisi")
    buy, sell = to_int(b.get("buy_price"), "Harga beli"), to_int(b.get("sell_price"), "Harga jual")
    stock = to_int(b.get("stock"), "Stok awal")
    unit = str(b.get("unit") or "pcs").strip() or "pcs"
    min_stock = to_int(b.get("min_stock", 5), "Batas minimum stok")  # US-7
    cur = c.execute("INSERT INTO products(name,buy_price,sell_price,unit,stock,min_stock) VALUES(?,?,?,?,?,?)", (name, buy, sell, unit, stock, min_stock))
    return 201, pub_product(c.execute("SELECT * FROM products WHERE id=?", (cur.lastrowid,)).fetchone(), "pemilik")

def update_product(c, u, p, q, b):
    row = c.execute("SELECT * FROM products WHERE id=?", (p["id"],)).fetchone()
    if not row: raise ApiError(404, "Barang tidak ditemukan")
    name = str(b.get("name", row["name"])).strip()
    if not name: raise ApiError(400, "Nama barang wajib diisi")
    buy = to_int(b.get("buy_price", row["buy_price"]), "Harga beli")
    sell = to_int(b.get("sell_price", row["sell_price"]), "Harga jual")
    stock = to_int(b.get("stock", row["stock"]), "Stok")  # koreksi stok awal; tambah stok normal lewat /api/restocks (US-5)
    min_stock = to_int(b.get("min_stock", row["min_stock"]), "Batas minimum stok")  # US-7
    unit = str(b.get("unit", row["unit"])).strip() or "pcs"
    active = 1 if b.get("active", bool(row["active"])) else 0
    c.execute("UPDATE products SET name=?,buy_price=?,sell_price=?,unit=?,stock=?,active=?,min_stock=? WHERE id=?", (name, buy, sell, unit, stock, active, min_stock, row["id"]))
    return 200, pub_product(c.execute("SELECT * FROM products WHERE id=?", (row["id"],)).fetchone(), "pemilik")

def delete_product(c, u, p, q, b):
    if not c.execute("SELECT 1 FROM products WHERE id=?", (p["id"],)).fetchone(): raise ApiError(404, "Barang tidak ditemukan")
    if c.execute("SELECT 1 FROM transaction_items WHERE product_id=? LIMIT 1", (p["id"],)).fetchone() or \
       c.execute("SELECT 1 FROM restocks WHERE product_id=? LIMIT 1", (p["id"],)).fetchone():
        raise ApiError(409, "Barang sudah punya riwayat transaksi, hanya bisa dinonaktifkan")
    c.execute("DELETE FROM products WHERE id=?", (p["id"],)); return 200, {"ok": True}

def get_sale(c, tid):
    t = c.execute("SELECT t.*, cu.name AS customer_name FROM transactions t LEFT JOIN customers cu ON cu.id=t.customer_id WHERE t.id=?", (tid,)).fetchone()
    if not t: raise ApiError(404, "Transaksi tidak ditemukan")
    d = dict(t); d["items"] = [dict(r) for r in c.execute("SELECT product_id,name,qty,sell_price FROM transaction_items WHERE transaction_id=?", (tid,))]
    return d

def create_sale(c, u, p, q, b):  # US-3, US-4, dan US-9 (kasbon / bayar nanti)
    items, merged = b.get("items"), {}
    if not isinstance(items, list) or not items: raise ApiError(400, "Keranjang masih kosong")
    kasbon = str(b.get("method") or "tunai").strip().lower() == "kasbon"
    customer = str(b.get("customer_name") or "").strip()[:60]
    if kasbon and not customer: raise ApiError(400, "Nama pelanggan wajib diisi untuk kasbon")
    paid = 0 if kasbon else to_int(b.get("paid"), "Uang bayar")
    for it in items:
        pid, qty = to_int(it.get("product_id"), "Barang"), to_int(it.get("qty"), "Jumlah")
        if qty < 1: raise ApiError(400, "Jumlah minimal 1")
        merged[pid] = merged.get(pid, 0) + qty
    c.execute("BEGIN IMMEDIATE")  # satu transaksi database: semua tersimpan atau tidak sama sekali
    try:
        lines, total = [], 0
        for pid, qty in merged.items():
            r = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
            if not r or not r["active"]: raise ApiError(400, "Ada barang yang tidak tersedia, muat ulang daftar barang")
            if qty > r["stock"]: raise ApiError(409, f"Stok {r['name']} tidak cukup (tersisa {r['stock']} {r['unit']})")
            lines.append((r, qty)); total += r["sell_price"] * qty
        if not kasbon and paid < total: raise ApiError(400, f"Uang bayar kurang Rp {total - paid:,}".replace(",", "."))
        cid = None
        if kasbon:  # nama pelanggan dicocokkan tanpa membedakan huruf besar/kecil; belum ada -> dibuat
            row = c.execute("SELECT id FROM customers WHERE name=?", (customer,)).fetchone()
            cid = row["id"] if row else c.execute("INSERT INTO customers(name) VALUES(?)", (customer,)).lastrowid
        now = now_wib().isoformat(timespec="seconds")
        cur = c.execute("INSERT INTO transactions(created_at,cashier_id,cashier_name,total,paid,change_amount,method,customer_id) VALUES(?,?,?,?,?,?,?,?)",
                        (now, u["id"], u["name"], total, paid, 0 if kasbon else paid - total, "Kasbon" if kasbon else "Tunai", cid))
        for r, qty in lines:
            c.execute("INSERT INTO transaction_items(transaction_id,product_id,name,qty,buy_price,sell_price) VALUES(?,?,?,?,?,?)",
                      (cur.lastrowid, r["id"], r["name"], qty, r["buy_price"], r["sell_price"]))
            c.execute("UPDATE products SET stock=stock-? WHERE id=?", (qty, r["id"]))  # US-4
        if kasbon:  # US-9: nilai piutang masuk ke buku kasbon pelanggan
            c.execute("INSERT INTO debt_entries(customer_id,kind,amount,date,label,transaction_id,created_at,created_by) VALUES(?,?,?,?,?,?,?,?)",
                      (cid, "debt", total, today_wib(), f"Transaksi #{cur.lastrowid}", cur.lastrowid, now, u["name"]))
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK"); raise
    return 201, get_sale(c, cur.lastrowid)

def sale_detail(c, u, p, q, b):
    d = get_sale(c, int(p["id"]))
    if u["role"] != "pemilik" and d["cashier_id"] != u["id"]: raise ApiError(403, "Akses ditolak")
    return 200, d

def low_stock(c, u, p, q, b):  # US-7: daftar "Perlu Restock" = barang aktif yang stoknya di bawah batas minimum
    rows = c.execute("SELECT * FROM products WHERE active=1 AND stock<min_stock ORDER BY stock-min_stock, name COLLATE NOCASE").fetchall()
    return 200, [pub_product(r, "pemilik") for r in rows]

def create_restock(c, u, p, q, b):  # US-5: barang masuk dari supplier
    pid, qty = to_int(b.get("product_id"), "Barang"), to_int(b.get("qty"), "Jumlah masuk")
    if qty < 1: raise ApiError(400, "Jumlah masuk minimal 1")
    supplier = str(b.get("supplier") or "").strip()
    if not supplier: raise ApiError(400, "Nama supplier wajib diisi")
    date = to_date(b["date"]) if b.get("date") else today_wib()
    paid, due = b.get("paid", True) not in (False, 0, "false"), None
    if not paid:  # US-13: barang diambil dari supplier tapi belum dibayar
        if not b.get("due_date"): raise ApiError(400, "Tanggal jatuh tempo wajib diisi untuk barang yang belum dibayar")
        due = to_date(b["due_date"], "Tanggal jatuh tempo")
        if due < date: raise ApiError(400, "Jatuh tempo tidak boleh sebelum tanggal barang masuk")
    c.execute("BEGIN IMMEDIATE")  # stok, harga beli, dan riwayat tersimpan bersamaan atau tidak sama sekali
    try:
        r = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if not r: raise ApiError(404, "Barang tidak ditemukan")
        buy = to_int(b["buy_price"], "Harga beli") if b.get("buy_price") not in (None, "") else r["buy_price"]
        c.execute("UPDATE products SET stock=stock+?, buy_price=? WHERE id=?", (qty, buy, pid))  # harga beli terbaru jadi acuan modal
        cur = c.execute("INSERT INTO restocks(product_id,product_name,qty,buy_price,supplier,date,created_at,created_by,paid,due_date,paid_date) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (pid, r["name"], qty, buy, supplier, date, now_wib().isoformat(timespec="seconds"), u["name"],
                         1 if paid else 0, due, date if paid else None))  # harga lama tetap di riwayat
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK"); raise
    return 201, dict(c.execute("SELECT * FROM restocks WHERE id=?", (cur.lastrowid,)).fetchone())

def list_restocks(c, u, p, q, b):  # riwayat barang masuk (US-5)
    sql, args = "SELECT * FROM restocks WHERE 1=1", []
    pid = (q.get("product_id") or [""])[0]
    if pid: sql += " AND product_id=?"; args.append(to_int(pid, "Barang"))
    return 200, [dict(r) for r in c.execute(sql + " ORDER BY date DESC, id DESC LIMIT 200", args)]

EXPENSE_COLS = "id,category,amount,date,note"

def expense_fields(b, row=None):
    g = (lambda k: b.get(k, row[k])) if row else b.get
    cat = str(g("category") or "").strip()
    if cat not in EXPENSE_CATEGORIES: raise ApiError(400, "Kategori harus salah satu dari: " + ", ".join(EXPENSE_CATEGORIES))
    amount = to_int(g("amount"), "Nominal")
    if amount < 1: raise ApiError(400, "Nominal harus lebih dari 0")
    return cat, amount, (to_date(g("date")) if g("date") else today_wib()), str(g("note") or "").strip()[:200]

def list_expenses(c, u, p, q, b):  # US-6
    sql, args = f"SELECT {EXPENSE_COLS} FROM expenses WHERE 1=1", []
    d = (q.get("date") or [""])[0]
    if d: sql += " AND date=?"; args.append(to_date(d))
    return 200, [dict(r) for r in c.execute(sql + " ORDER BY date DESC, id DESC LIMIT 500", args)]

def create_expense(c, u, p, q, b):
    cat, amount, date, note = expense_fields(b)
    cur = c.execute("INSERT INTO expenses(category,amount,date,note,created_at) VALUES(?,?,?,?,?)", (cat, amount, date, note, now_wib().isoformat(timespec="seconds")))
    return 201, dict(c.execute(f"SELECT {EXPENSE_COLS} FROM expenses WHERE id=?", (cur.lastrowid,)).fetchone())

def update_expense(c, u, p, q, b):
    row = c.execute("SELECT * FROM expenses WHERE id=?", (p["id"],)).fetchone()
    if not row: raise ApiError(404, "Pengeluaran tidak ditemukan")
    cat, amount, date, note = expense_fields(b, row)
    c.execute("UPDATE expenses SET category=?,amount=?,date=?,note=? WHERE id=?", (cat, amount, date, note, row["id"]))
    return 200, dict(c.execute(f"SELECT {EXPENSE_COLS} FROM expenses WHERE id=?", (row["id"],)).fetchone())

def delete_expense(c, u, p, q, b):
    if not c.execute("SELECT 1 FROM expenses WHERE id=?", (p["id"],)).fetchone(): raise ApiError(404, "Pengeluaran tidak ditemukan")
    c.execute("DELETE FROM expenses WHERE id=?", (p["id"],)); return 200, {"ok": True}

def daily_data(c, day):  # US-8: hanya transaksi sah (yang dibatalkan, US-11, tidak dihitung)
    t = c.execute("SELECT COALESCE(SUM(total),0) AS omzet, COUNT(*) AS n FROM transactions WHERE status='sah' AND substr(created_at,1,10)=?", (day,)).fetchone()
    top = c.execute("SELECT MAX(i.name) AS name, SUM(i.qty) AS qty FROM transaction_items i JOIN transactions t ON t.id=i.transaction_id "
                    "WHERE t.status='sah' AND substr(t.created_at,1,10)=? GROUP BY i.product_id ORDER BY SUM(i.qty) DESC, MAX(i.name) LIMIT 10", (day,)).fetchall()
    return {"date": day, "omzet": t["omzet"], "transaction_count": t["n"], "top_products": [dict(r) for r in top]}

def daily_report(c, u, p, q, b):
    return 200, daily_data(c, to_date((q.get("date") or [today_wib()])[0]))

def period_range(period, day):  # minggu = Senin-Minggu, bulan = tanggal 1 sampai akhir bulan
    d = datetime.strptime(day, "%Y-%m-%d").date()
    if period == "week": start = d - timedelta(days=d.weekday()); end = start + timedelta(days=6)
    elif period == "month": start = d.replace(day=1); end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    else: raise ApiError(400, "Periode harus week atau month")
    return start.isoformat(), end.isoformat()

def profit_data(c, period, day):  # US-10: penjualan - harga beli barang terjual - pengeluaran operasional
    start, end = period_range(period, day)
    t = c.execute("SELECT COALESCE(SUM(total),0) AS sales, COUNT(*) AS n FROM transactions WHERE status='sah' AND substr(created_at,1,10) BETWEEN ? AND ?", (start, end)).fetchone()
    cost = c.execute("SELECT COALESCE(SUM(i.qty*i.buy_price),0) FROM transaction_items i JOIN transactions t ON t.id=i.transaction_id "
                     "WHERE t.status='sah' AND substr(t.created_at,1,10) BETWEEN ? AND ?", (start, end)).fetchone()[0]
    exp = c.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE date BETWEEN ? AND ?", (start, end)).fetchone()[0]
    return {"period": period, "start": start, "end": end, "sales": t["sales"], "cost": cost, "expenses": exp,
            "profit": t["sales"] - cost - exp, "transaction_count": t["n"]}

def profit_report(c, u, p, q, b):
    return 200, profit_data(c, (q.get("period") or ["week"])[0], to_date((q.get("date") or [today_wib()])[0]))

MONTHS_ID = ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember")
def long_date(s):
    d = datetime.strptime(s, "%Y-%m-%d"); return f"{d.day} {MONTHS_ID[d.month - 1]} {d.year}"
def rupiah(n): return ("-" if n < 0 else "") + "Rp " + f"{abs(int(n)):,}".replace(",", ".")

def sales_doc(d):  # isi file = isi layar Laporan Harian
    return {"title": "Laporan Penjualan Harian", "subtitle": f"Kios 81A \u00b7 {long_date(d['date'])}",
            "summary": [("Omzet", d["omzet"], "money"), ("Jumlah transaksi", d["transaction_count"], "int")],
            "table_title": "Produk terlaris", "headers": ["No", "Produk", "Terjual"],
            "rows": [[i + 1, t["name"], t["qty"]] for i, t in enumerate(d["top_products"])], "empty": "Tidak ada penjualan pada tanggal ini."}

def profit_doc(d):  # isi file = isi layar Laba Rugi
    label = "Mingguan" if d["period"] == "week" else "Bulanan"
    return {"title": f"Laporan Laba Rugi {label}", "subtitle": f"Kios 81A \u00b7 Periode {long_date(d['start'])} s.d. {long_date(d['end'])}",
            "summary": [("Penjualan", d["sales"], "money"), ("Modal barang terjual", d["cost"], "money"), ("Pengeluaran", d["expenses"], "money"),
                        ("Keuntungan bersih" if d["profit"] >= 0 else "Kerugian", d["profit"], "money")],
            "table_title": None, "headers": [], "rows": [], "empty": None}

def make_pdf(doc):  # PDF sederhana (font bawaan Helvetica), tanpa library tambahan
    W, H, M = 595, 842, 50
    pages, ops, y = [], [], H - M
    esc = lambda t: t.encode("cp1252", "replace").decode("cp1252").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    def line(cells, size=11, bold=False, gap=18):
        nonlocal y, ops
        if y - gap < M: pages.append(ops); ops, y = [], H - M
        for x, t in cells: ops.append(f"BT /{'F2' if bold else 'F1'} {size} Tf {x} {y:.1f} Td ({esc(str(t))}) Tj ET")
        y -= gap
    line([(M, doc["title"])], 18, True, 26)
    line([(M, doc["subtitle"])], 10, False, 14)
    ops.append(f"0.6 w {M} {y:.1f} m {W - M} {y:.1f} l S"); y -= 18
    for label, val, kind in doc["summary"]:
        line([(M, label), (330, rupiah(val) if kind == "money" else f"{val:,}".replace(",", "."))], 12)
    if doc.get("table_title"):
        y -= 10; line([(M, doc["table_title"])], 13, True, 22)
        line([(M, doc["headers"][0]), (M + 40, doc["headers"][1]), (460, doc["headers"][2])], 11, True)
        for no, name, qty in doc["rows"]: line([(M, no), (M + 40, str(name)[:48]), (460, qty)])
        if not doc["rows"]: line([(M, doc["empty"])], 11)
    pages.append(ops)
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            f"<< /Type /Pages /Kids [{' '.join(f'{5 + 2 * i} 0 R' for i in range(len(pages)))}] /Count {len(pages)} >>".encode(),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    for i, page_ops in enumerate(pages):
        stream = "\n".join(page_ops).encode("cp1252", "replace")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W} {H}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {6 + 2 * i} 0 R >>".encode())
        objs.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for i, o in enumerate(objs, 1):
        offsets.append(out.tell()); out.write(f"{i} 0 obj\n".encode() + o + b"\nendobj\n")
    xref = out.tell(); out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets: out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()

def make_xlsx(doc):  # Excel (.xlsx) sederhana, tanpa library tambahan; angka disimpan sebagai angka asli
    rows = [[(doc["title"], "title")], [(doc["subtitle"], "text")], []]
    for label, val, kind in doc["summary"]: rows.append([(label, "bold"), (val, "money" if kind == "money" else "int")])
    if doc.get("table_title"):
        rows += [[], [(doc["table_title"], "bold")], [(h, "bold") for h in doc["headers"]]]
        for r in doc["rows"]: rows.append([(v, "int" if isinstance(v, int) else "text") for v in r])
        if not doc["rows"]: rows.append([(doc["empty"], "text")])
    style = {"text": 0, "bold": 1, "title": 2, "money": 3, "int": 4}
    def cell(ci, ri, v, st):
        ref, sid = f"{'ABCDEFG'[ci]}{ri}", style[st]
        if isinstance(v, int) and not isinstance(v, bool): return f'<c r="{ref}" s="{sid}"><v>{v}</v></c>'
        return f'<c r="{ref}" s="{sid}" t="inlineStr"><is><t xml:space="preserve">{xml_escape(str(v))}</t></is></c>'
    body = "".join(f'<row r="{ri}">' + "".join(cell(ci, ri, v, st) for ci, (v, st) in enumerate(r)) + "</row>" for ri, r in enumerate(rows, 1) if r)
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<?xml version="1.0" encoding="UTF-8"?><workbook {ns} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Laporan" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<?xml version="1.0" encoding="UTF-8"?><styleSheet {ns}><numFmts count="1"><numFmt numFmtId="164" formatCode="&quot;Rp &quot;#,##0"/></numFmts><fonts count="3"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="14"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="5"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        "xl/worksheets/sheet1.xml": f'<?xml version="1.0" encoding="UTF-8"?><worksheet {ns}><cols><col min="1" max="1" width="34" customWidth="1"/><col min="2" max="2" width="34" customWidth="1"/><col min="3" max="3" width="14" customWidth="1"/></cols><sheetData>{body}</sheetData></worksheet>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in files.items(): z.writestr(name, xml)
    return buf.getvalue()

def export_report(c, u, p, q, b):  # US-14: unduh laporan penjualan / laba rugi sebagai PDF atau Excel
    kind, fmt = (q.get("type") or ["sales"])[0], (q.get("format") or ["pdf"])[0]
    day, period = to_date((q.get("date") or [today_wib()])[0]), (q.get("period") or ["week"])[0]
    if kind == "sales": doc, base = sales_doc(daily_data(c, day)), f"laporan-penjualan-{day}"
    elif kind == "profit":
        d = profit_data(c, period, day); doc, base = profit_doc(d), f"laporan-laba-rugi-{period}-{d['start']}"
    else: raise ApiError(400, "Jenis laporan harus sales atau profit")
    if fmt == "pdf": return 200, Download(make_pdf(doc), "application/pdf", base + ".pdf")
    if fmt == "xlsx": return 200, Download(make_xlsx(doc), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", base + ".xlsx")
    raise ApiError(400, "Format harus pdf atau xlsx")

# ---------- US-9 buku kasbon ----------
def balance(c, cid):
    return c.execute("SELECT COALESCE(SUM(CASE kind WHEN 'debt' THEN amount ELSE -amount END),0) FROM debt_entries WHERE customer_id=? AND voided=0", (cid,)).fetchone()[0]

def customer_dict(c, row):
    entries = [dict(r) for r in c.execute("SELECT id,date,label,amount,kind FROM debt_entries WHERE customer_id=? AND voided=0 ORDER BY id", (row["id"],))]
    return {"id": row["id"], "name": row["name"], "balance": balance(c, row["id"]), "entries": entries}

def list_customers(c, u, p, q, b):
    return 200, [customer_dict(c, r) for r in c.execute("SELECT * FROM customers ORDER BY name COLLATE NOCASE")]

def pay_debt(c, u, p, q, b):  # pembayaran cicilan atau pelunasan; sisa utang otomatis ter-update
    amount = to_int(b.get("amount"), "Jumlah dibayar")
    if amount < 1: raise ApiError(400, "Jumlah dibayar minimal 1")
    day = to_date(b["date"]) if b.get("date") else today_wib()
    c.execute("BEGIN IMMEDIATE")
    try:
        cu = c.execute("SELECT * FROM customers WHERE id=?", (p["id"],)).fetchone()
        if not cu: raise ApiError(404, "Pelanggan tidak ditemukan")
        bal = balance(c, cu["id"])
        if amount > bal: raise ApiError(409, f"Pembayaran melebihi sisa utang (Rp {bal:,})".replace(",", "."))
        c.execute("INSERT INTO debt_entries(customer_id,kind,amount,date,label,created_at,created_by) VALUES(?,?,?,?,?,?,?)",
                  (cu["id"], "payment", amount, day, "Pelunasan" if amount == bal else "Bayar cicilan", now_wib().isoformat(timespec="seconds"), u["name"]))
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK"); raise
    return 201, customer_dict(c, cu)

# ---------- US-11 riwayat dan pembatalan transaksi (pemilik) ----------
def list_sales(c, u, p, q, b):
    day = to_date((q.get("date") or [today_wib()])[0])
    rows = c.execute("SELECT t.*, cu.name AS customer_name FROM transactions t LEFT JOIN customers cu ON cu.id=t.customer_id "
                     "WHERE substr(t.created_at,1,10)=? ORDER BY t.id DESC", (day,)).fetchall()
    out = []
    for r in rows:
        d = dict(r); d["items"] = [dict(i) for i in c.execute("SELECT product_id,name,qty,sell_price FROM transaction_items WHERE transaction_id=?", (r["id"],))]; out.append(d)
    return 200, out

def cancel_sale(c, u, p, q, b):  # stok kembali, omzet berkurang, alasan wajib tercatat
    reason = str(b.get("reason") or "").strip()
    if not reason: raise ApiError(400, "Alasan pembatalan wajib diisi")
    tid = int(p["id"])
    c.execute("BEGIN IMMEDIATE")
    try:
        t = c.execute("SELECT * FROM transactions WHERE id=?", (tid,)).fetchone()
        if not t: raise ApiError(404, "Transaksi tidak ditemukan")
        if t["status"] == "batal": raise ApiError(409, "Transaksi ini sudah dibatalkan")
        if t["method"] == "Kasbon":
            d = c.execute("SELECT id,customer_id FROM debt_entries WHERE transaction_id=? AND kind='debt' AND voided=0", (tid,)).fetchone()
            if d:
                left = balance(c, d["customer_id"]) - t["total"]
                if left < 0: raise ApiError(409, "Tidak bisa dibatalkan: pelanggan sudah membayar sebagian utangnya, sisa utang lebih kecil dari nilai transaksi ini")
                c.execute("UPDATE debt_entries SET voided=1 WHERE id=?", (d["id"],))
        for it in c.execute("SELECT product_id,qty FROM transaction_items WHERE transaction_id=?", (tid,)).fetchall():
            c.execute("UPDATE products SET stock=stock+? WHERE id=?", (it["qty"], it["product_id"]))
        c.execute("UPDATE transactions SET status='batal', cancel_reason=?, cancelled_at=?, cancelled_by=? WHERE id=?",
                  (reason, now_wib().isoformat(timespec="seconds"), u["name"], tid))
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK"); raise
    return 200, get_sale(c, tid)

# ---------- US-12 opname stok dan barang rusak / dipakai sendiri (pemilik) ----------
ADJ_COLS = "id,product_id,product_name,kind,before_qty,after_qty,diff,reason,date"
WRITEOFF_REASONS = ("Rusak", "Kedaluwarsa", "Pakai Sendiri", "Susut")

def list_adjustments(c, u, p, q, b):
    sql, args = f"SELECT {ADJ_COLS} FROM stock_adjustments WHERE 1=1", []
    kind = (q.get("kind") or [""])[0]
    if kind:
        if kind not in ("opname", "rusak"): raise ApiError(400, "Jenis harus opname atau rusak")
        sql += " AND kind=?"; args.append(kind)
    return 200, [dict(r) for r in c.execute(sql + " ORDER BY id DESC LIMIT 100", args)]

def add_adjustment(c, r, kind, after, reason, u):
    cur = c.execute("INSERT INTO stock_adjustments(product_id,product_name,kind,before_qty,after_qty,diff,reason,date,created_at,created_by) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (r["id"], r["name"], kind, r["stock"], after, after - r["stock"], reason, today_wib(), now_wib().isoformat(timespec="seconds"), u["name"]))
    c.execute("UPDATE products SET stock=? WHERE id=?", (after, r["id"]))
    return cur.lastrowid

def create_stocktake(c, u, p, q, b):  # opname: stok fisik dimasukkan, sistem hitung selisih, stok disesuaikan, riwayat disimpan
    items = b.get("items")
    if not isinstance(items, list) or not items: raise ApiError(400, "Isi stok di rak minimal untuk satu barang")
    rows, seen = [], set()
    for it in items:
        pid, phys = to_int(it.get("product_id"), "Barang"), to_int(it.get("physical"), "Stok di rak")
        if pid in seen: raise ApiError(400, "Barang yang sama diisi dua kali")
        seen.add(pid); rows.append((pid, phys))
    c.execute("BEGIN IMMEDIATE")
    try:
        ids, same = [], 0
        for pid, phys in rows:
            r = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
            if not r: raise ApiError(404, "Barang tidak ditemukan")
            if phys == r["stock"]: same += 1; continue
            ids.append(add_adjustment(c, r, "opname", phys, "Opname stok", u))
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK"); raise
    return 201, {"adjusted": [dict(c.execute(f"SELECT {ADJ_COLS} FROM stock_adjustments WHERE id=?", (i,)).fetchone()) for i in ids], "unchanged": same}

def create_writeoff(c, u, p, q, b):  # barang rusak / kedaluwarsa / dipakai sendiri / susut: stok berkurang
    pid, qty = to_int(b.get("product_id"), "Barang"), to_int(b.get("qty"), "Jumlah")
    if qty < 1: raise ApiError(400, "Jumlah minimal 1")
    reason = str(b.get("reason") or "").strip()
    if reason not in WRITEOFF_REASONS: raise ApiError(400, "Alasan harus salah satu dari: " + ", ".join(WRITEOFF_REASONS))
    c.execute("BEGIN IMMEDIATE")
    try:
        r = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if not r: raise ApiError(404, "Barang tidak ditemukan")
        if qty > r["stock"]: raise ApiError(409, f"Stok {r['name']} hanya {r['stock']}")
        aid = add_adjustment(c, r, "rusak", r["stock"] - qty, reason, u)
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK"); raise
    return 201, dict(c.execute(f"SELECT {ADJ_COLS} FROM stock_adjustments WHERE id=?", (aid,)).fetchone())

# ---------- US-13 utang supplier (pemilik) ----------
DEBT_COLS = "id,product_id,product_name,qty,buy_price,supplier,date,due_date,paid,paid_date"

def supplier_debt(r, today):
    d = dict(r); d["total"] = d["qty"] * d["buy_price"]; d["paid"] = bool(d["paid"])
    d["status"] = "Lunas" if d["paid"] else ("Jatuh tempo" if d["due_date"] < today else "Belum dibayar")
    return d

def list_supplier_debts(c, u, p, q, b):  # hanya barang masuk yang dicatat "belum dibayar" (punya tanggal jatuh tempo)
    t = today_wib()
    return 200, [supplier_debt(r, t) for r in c.execute(f"SELECT {DEBT_COLS} FROM restocks WHERE due_date IS NOT NULL ORDER BY paid, due_date, id")]

def pay_supplier_debt(c, u, p, q, b):
    day = to_date(b["date"]) if b.get("date") else today_wib()
    c.execute("BEGIN IMMEDIATE")
    try:
        r = c.execute(f"SELECT {DEBT_COLS} FROM restocks WHERE id=?", (p["id"],)).fetchone()
        if not r: raise ApiError(404, "Catatan barang masuk tidak ditemukan")
        if r["due_date"] is None: raise ApiError(409, "Barang ini sudah dibayar saat dicatat")
        if r["paid"]: raise ApiError(409, "Utang ini sudah lunas")
        c.execute("UPDATE restocks SET paid=1, paid_date=? WHERE id=?", (day, r["id"]))
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK"); raise
    return 200, supplier_debt(c.execute(f"SELECT {DEBT_COLS} FROM restocks WHERE id=?", (r["id"],)).fetchone(), today_wib())

# ---------- koneksi aplikasi HP ----------
def ping(c, u, p, q, b): return 200, {"ok": True, "app": "WarungKu", "version": APP_VERSION}  # publik: dipakai aplikasi HP untuk memeriksa alamat server

def server_info(c, u, p, q, b):  # alamat laptop untuk diisi di aplikasi HP (ditampilkan di Beranda pemilik)
    return 200, {"port": SERVER_PORT, "addresses": [f"http://{ip}:{SERVER_PORT}" for ip in lan_ips()]}

# (metode, pola, fungsi, akses) akses: None=publik, "any"=sudah login, "pemilik"=khusus pemilik
ROUTES = [
    ("POST", r"/api/login", login, None), ("POST", r"/api/logout", logout, "any"), ("GET", r"/api/me", me, "any"),
    ("GET", r"/api/ping", ping, None), ("GET", r"/api/server-info", server_info, "pemilik"),
    ("GET", r"/api/reports", reports, "pemilik"), ("GET", r"/api/reports/daily", daily_report, "pemilik"),
    ("GET", r"/api/reports/profit", profit_report, "pemilik"), ("GET", r"/api/reports/export", export_report, "pemilik"),
    ("GET", r"/api/low-stock", low_stock, "pemilik"),
    ("GET", r"/api/restocks", list_restocks, "pemilik"), ("POST", r"/api/restocks", create_restock, "pemilik"),
    ("GET", r"/api/expenses", list_expenses, "pemilik"), ("POST", r"/api/expenses", create_expense, "pemilik"),
    ("PUT", r"/api/expenses/(?P<id>\d+)", update_expense, "pemilik"), ("DELETE", r"/api/expenses/(?P<id>\d+)", delete_expense, "pemilik"),
    ("GET", r"/api/products", list_products, "any"), ("POST", r"/api/products", create_product, "pemilik"),
    ("PUT", r"/api/products/(?P<id>\d+)", update_product, "pemilik"), ("DELETE", r"/api/products/(?P<id>\d+)", delete_product, "pemilik"),
    ("POST", r"/api/sales", create_sale, "any"), ("GET", r"/api/sales", list_sales, "pemilik"),
    ("GET", r"/api/sales/(?P<id>\d+)", sale_detail, "any"), ("POST", r"/api/sales/(?P<id>\d+)/cancel", cancel_sale, "pemilik"),
    ("GET", r"/api/customers", list_customers, "any"), ("POST", r"/api/customers/(?P<id>\d+)/payments", pay_debt, "any"),
    ("POST", r"/api/stocktakes", create_stocktake, "pemilik"), ("POST", r"/api/writeoffs", create_writeoff, "pemilik"),
    ("GET", r"/api/adjustments", list_adjustments, "pemilik"),
    ("GET", r"/api/supplier-debts", list_supplier_debts, "pemilik"), ("POST", r"/api/restocks/(?P<id>\d+)/pay", pay_supplier_debt, "pemilik"),
]

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a): pass

    def reply(self, code, data, ctype="application/json; charset=utf-8", headers=None):
        raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)

    def serve_static(self, path):  # berkas hasil build tampilan (assets/*.js, *.css, gambar, font)
        full = os.path.abspath(os.path.join(WEB_DIR, os.path.normpath(unquote(path).lstrip("/\\"))))
        if not full.startswith(WEB_DIR + os.sep) or not os.path.isfile(full):  # tolak "../" dan berkas di luar folder tampilan
            return self.reply(404, {"error": "Tidak ditemukan"})
        ctype = MIME.get(os.path.splitext(full)[1].lower()) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as f:
            return self.reply(200, f.read(), ctype + ("; charset=utf-8" if ctype.startswith("text/") or ctype == "application/json" else ""))

    def handle_any(self, method):
        path, query = urlparse(self.path).path, parse_qs(urlparse(self.path).query)
        if method == "GET" and path in ("/", "/index.html"):
            with open(INDEX, "rb") as f: return self.reply(200, f.read(), "text/html; charset=utf-8")
        if method == "GET" and not path.startswith("/api"): return self.serve_static(path)
        c = None
        try:
            for m, pat, fn, access in ROUTES:
                mt = re.fullmatch(pat, path)
                if m != method or not mt: continue
                c = db(); user = None
                if access:
                    tok = self.headers.get("Authorization", "")[7:]
                    row = c.execute("SELECT u.*, s.token, s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?", (tok,)).fetchone() if tok else None
                    if not row or row["expires_at"] < datetime.now().isoformat(): raise ApiError(401, "Silakan login terlebih dahulu")
                    user = dict(row)
                    if access == "pemilik" and user["role"] != "pemilik": raise ApiError(403, "Akses ditolak: hanya untuk pemilik")
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}") if n else {}
                    if not isinstance(body, dict): raise ValueError
                except ValueError: raise ApiError(400, "Format data tidak valid")
                code, data = fn(c, user, mt.groupdict(), query, body)
                if isinstance(data, Download):
                    return self.reply(code, data.data, data.ctype, {"Content-Disposition": f'attachment; filename="{data.filename}"'})
                return self.reply(code, data)
            raise ApiError(404, "Halaman tidak ditemukan")
        except ApiError as e: self.reply(e.code, {"error": e.msg})
        except Exception: traceback.print_exc(); self.reply(500, {"error": "Terjadi kesalahan pada server"})
        finally:
            if c: c.close()

    def do_GET(self): self.handle_any("GET")
    def do_POST(self): self.handle_any("POST")
    def do_PUT(self): self.handle_any("PUT")
    def do_DELETE(self): self.handle_any("DELETE")

def make_server(port=8000):
    global SERVER_PORT
    init_db(); srv = ThreadingHTTPServer((os.environ.get("WARUNGKU_HOST", "0.0.0.0"), port), Handler)
    SERVER_PORT = srv.server_address[1]; return srv

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    srv = make_server(port)
    hp = "\n".join(f"           http://{ip}:{port}" for ip in lan_ips()) or "           (alamat WiFi laptop tidak terdeteksi)"
    print(f"WarungKu berjalan.\n  Laptop : http://localhost:{port}\n  HP (satu WiFi), isi alamat ini di aplikasi HP:\n{hp}\n  Akun   : pemilik/pemilik123 , kasir/kasir123\nTekan Ctrl+C untuk berhenti.")
    try: srv.serve_forever()
    except KeyboardInterrupt: print("\nBerhenti.")
