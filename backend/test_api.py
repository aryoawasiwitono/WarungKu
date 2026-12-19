"""Tes otomatis Sprint 1, 2, dan 3 (US-1 sampai US-14) - satu tes per Acceptance Criteria. Jalankan: python test_api.py"""
import io, json, os, sqlite3, sys, tempfile, threading, unittest, urllib.error, urllib.request, zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

os.environ["WARUNGKU_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server

PORT = 8765
URL = f"http://localhost:{PORT}"

def call(method, path, body=None, token=None):
    req = urllib.request.Request(URL + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    try:
        with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

class Sprint1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.make_server(PORT)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.owner = call("POST", "/api/login", {"username": "pemilik", "password": "pemilik123"})[1]["token"]
        cls.cashier = call("POST", "/api/login", {"username": "kasir", "password": "kasir123"})[1]["token"]

    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()

    def product(self, name="Indomie", buy=2500, sell=3000, stock=10):
        s, d = call("POST", "/api/products", {"name": name, "buy_price": buy, "sell_price": sell, "stock": stock, "unit": "pcs"}, self.owner)
        self.assertEqual(s, 201); return d

    def stock(self, pid):
        return next(p["stock"] for p in call("GET", "/api/products", token=self.owner)[1] if p["id"] == pid)

    # ---- US-1
    def test_us1_pemilik_dan_kasir_bisa_login(self):
        for u, pw, role in (("pemilik", "pemilik123", "pemilik"), ("kasir", "kasir123", "kasir")):
            s, d = call("POST", "/api/login", {"username": u, "password": pw})
            self.assertEqual((s, d["user"]["role"]), (200, role))

    def test_us1_password_salah_ditolak_dengan_pesan(self):
        s, d = call("POST", "/api/login", {"username": "kasir", "password": "salah"})
        self.assertEqual(s, 401); self.assertEqual(d["error"], "Username atau password salah")

    def test_us1_kasir_tidak_bisa_laporan_dan_atur_harga(self):
        self.assertEqual(call("GET", "/api/reports", token=self.cashier)[0], 403)
        self.assertEqual(call("GET", "/api/reports", token=self.owner)[0], 200)
        p = self.product("Kopi")
        self.assertEqual(call("PUT", f"/api/products/{p['id']}", {"sell_price": 1}, self.cashier)[0], 403)
        self.assertEqual(call("POST", "/api/products", {"name": "X"}, self.cashier)[0], 403)

    def test_us1_tanpa_login_ditolak(self):
        self.assertEqual(call("GET", "/api/products")[0], 401)

    # ---- US-2
    def test_us2_tambah_produk_muncul_di_daftar(self):
        p = self.product("Teh Botol")
        self.assertIn(p["id"], [x["id"] for x in call("GET", "/api/products", token=self.owner)[1]])

    def test_us2_field_wajib(self):
        for bad in ({"name": "", "buy_price": 1, "sell_price": 2, "stock": 1}, {"name": "A", "sell_price": 2, "stock": 1},
                    {"name": "A", "buy_price": 1, "stock": 1}, {"name": "A", "buy_price": 1, "sell_price": 2},
                    {"name": "A", "buy_price": -1, "sell_price": 2, "stock": 1}):
            self.assertEqual(call("POST", "/api/products", bad, self.owner)[0], 400, bad)

    def test_us2_produk_berriwayat_hanya_bisa_dinonaktifkan(self):
        p = self.product("Gula")
        call("POST", "/api/sales", {"items": [{"product_id": p["id"], "qty": 1}], "paid": 5000}, self.cashier)
        s, d = call("DELETE", f"/api/products/{p['id']}", token=self.owner)
        self.assertEqual(s, 409)
        self.assertEqual(call("PUT", f"/api/products/{p['id']}", {"active": False}, self.owner)[1]["active"], False)
        self.assertNotIn(p["id"], [x["id"] for x in call("GET", "/api/products", token=self.cashier)[1]])

    def test_us2_produk_tanpa_riwayat_bisa_dihapus(self):
        p = self.product("Sementara")
        self.assertEqual(call("DELETE", f"/api/products/{p['id']}", token=self.owner)[0], 200)

    def test_us2_kasir_tidak_melihat_harga_beli(self):
        self.product("Rahasia")
        self.assertTrue(all("buy_price" not in x for x in call("GET", "/api/products", token=self.cashier)[1]))

    # ---- US-3
    def test_us3_beberapa_produk_total_kembalian_dan_detail(self):
        a, b = self.product("A", 1000, 2000, 10), self.product("B", 500, 1500, 10)
        s, d = call("POST", "/api/sales", {"items": [{"product_id": a["id"], "qty": 2}, {"product_id": b["id"], "qty": 3}], "paid": 10000}, self.cashier)
        self.assertEqual(s, 201)
        self.assertEqual((d["total"], d["paid"], d["change_amount"]), (8500, 10000, 1500))
        self.assertEqual((d["cashier_name"], len(d["items"])), ("Kasir", 2))
        self.assertRegex(d["created_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
        self.assertEqual(call("GET", f"/api/sales/{d['id']}", token=self.cashier)[1]["total"], 8500)

    def test_us3_uang_bayar_kurang_ditolak(self):
        p = self.product("C", 1, 5000, 5)
        s, d = call("POST", "/api/sales", {"items": [{"product_id": p["id"], "qty": 1}], "paid": 4000}, self.cashier)
        self.assertEqual(s, 400); self.assertEqual(self.stock(p["id"]), 5)

    def test_us3_keranjang_kosong_ditolak(self):
        self.assertEqual(call("POST", "/api/sales", {"items": [], "paid": 0}, self.cashier)[0], 400)

    def test_us3_harga_dihitung_server_bukan_dari_klien(self):
        p = self.product("D", 1, 7000, 5)
        s, d = call("POST", "/api/sales", {"items": [{"product_id": p["id"], "qty": 1, "sell_price": 1}], "paid": 7000}, self.cashier)
        self.assertEqual(d["total"], 7000)

    # ---- US-4
    def test_us4_stok_berkurang_setelah_transaksi(self):
        p = self.product("E", 1, 1000, 10)
        call("POST", "/api/sales", {"items": [{"product_id": p["id"], "qty": 4}], "paid": 4000}, self.cashier)
        self.assertEqual(self.stock(p["id"]), 6)

    def test_us4_melebihi_stok_ditolak_dan_stok_tidak_berubah(self):
        a, b = self.product("F", 1, 1000, 5), self.product("G", 1, 1000, 2)
        s, d = call("POST", "/api/sales", {"items": [{"product_id": a["id"], "qty": 3}, {"product_id": b["id"], "qty": 3}], "paid": 99999}, self.cashier)
        self.assertEqual(s, 409); self.assertIn("tidak cukup", d["error"])
        self.assertEqual((self.stock(a["id"]), self.stock(b["id"])), (5, 2))  # tidak ada yang berkurang (atomik)

    def test_us4_qty_sama_dengan_stok_boleh_lalu_stok_nol(self):
        p = self.product("H", 1, 1000, 3)
        self.assertEqual(call("POST", "/api/sales", {"items": [{"product_id": p["id"], "qty": 3}], "paid": 3000}, self.cashier)[0], 201)
        self.assertEqual(self.stock(p["id"]), 0)

    def test_us4_produk_nonaktif_tidak_bisa_dijual(self):
        p = self.product("I", 1, 1000, 3)
        call("PUT", f"/api/products/{p['id']}", {"active": False}, self.owner)
        self.assertEqual(call("POST", "/api/sales", {"items": [{"product_id": p["id"], "qty": 1}], "paid": 1000}, self.cashier)[0], 400)

class Sprint2(unittest.TestCase):
    """US-5 sampai US-8. Memakai database tersendiri agar angka laporan bisa dicek persis."""
    PORT2 = 8766

    @classmethod
    def setUpClass(cls):
        cls.old_db = server.DB_PATH
        server.DB_PATH = os.path.join(tempfile.mkdtemp(), "sprint2.db")
        cls.srv = server.make_server(cls.PORT2)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.owner = cls.login("pemilik", "pemilik123")
        cls.cashier = cls.login("kasir", "kasir123")

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); server.DB_PATH = cls.old_db

    @classmethod
    def login(cls, u, pw): return cls.call("POST", "/api/login", {"username": u, "password": pw})[1]["token"]

    @classmethod
    def call(cls, method, path, body=None, token=None):
        global URL
        old, URL = URL, f"http://localhost:{cls.PORT2}"
        try: return call(method, path, body, token)
        finally: URL = old

    def c(self, method, path, body=None, tok=None): return self.call(method, path, body, tok or self.owner)

    def product(self, name, buy=2000, sell=3000, stock=10, **extra):
        s, d = self.c("POST", "/api/products", {"name": name, "buy_price": buy, "sell_price": sell, "stock": stock, **extra})
        self.assertEqual(s, 201); return d

    def get_product(self, pid): return next(p for p in self.c("GET", "/api/products")[1] if p["id"] == pid)

    # ---- US-5 barang masuk dari supplier
    def test_us5_stok_bertambah_dan_harga_beli_diperbarui(self):
        p = self.product("Gula", buy=2500, stock=10)
        s, d = self.c("POST", "/api/restocks", {"product_id": p["id"], "qty": 5, "buy_price": 3000, "supplier": "Toko Berkah", "date": "2026-11-20"})
        self.assertEqual(s, 201)
        self.assertEqual((d["qty"], d["buy_price"], d["supplier"], d["date"]), (5, 3000, "Toko Berkah", "2026-11-20"))
        now = self.get_product(p["id"]); self.assertEqual((now["stock"], now["buy_price"]), (15, 3000))

    def test_us5_riwayat_harga_lama_tidak_hilang(self):
        p = self.product("Minyak", buy=1000, stock=0)
        for price in (1200, 1500): self.c("POST", "/api/restocks", {"product_id": p["id"], "qty": 2, "buy_price": price, "supplier": "A"})
        hist = self.c("GET", f"/api/restocks?product_id={p['id']}")[1]
        self.assertEqual(sorted(h["buy_price"] for h in hist), [1200, 1500])
        self.assertEqual(self.get_product(p["id"])["buy_price"], 1500)

    def test_us5_harga_beli_boleh_tidak_diisi_dan_tanggal_otomatis_hari_ini(self):
        p = self.product("Teh", buy=700, stock=1)
        s, d = self.c("POST", "/api/restocks", {"product_id": p["id"], "qty": 3, "supplier": "B"})
        self.assertEqual((s, d["buy_price"], d["date"]), (201, 700, server.today_wib()))

    def test_us5_data_wajib_dan_hak_akses(self):
        p = self.product("Kopi")
        ok = {"product_id": p["id"], "qty": 1, "supplier": "C"}
        self.assertEqual(self.c("POST", "/api/restocks", {**ok, "supplier": " "})[0], 400)
        self.assertEqual(self.c("POST", "/api/restocks", {**ok, "qty": 0})[0], 400)
        self.assertEqual(self.c("POST", "/api/restocks", {**ok, "date": "20-11-2026"})[0], 400)
        self.assertEqual(self.c("POST", "/api/restocks", {**ok, "product_id": 99999})[0], 404)
        self.assertEqual(self.c("POST", "/api/restocks", ok, self.cashier)[0], 403)
        self.assertEqual(self.c("GET", "/api/restocks", tok=self.cashier)[0], 403)
        self.assertEqual(self.get_product(p["id"])["stock"], 10)  # semua yang ditolak tidak mengubah stok

    def test_us5_barang_yang_punya_riwayat_restock_tidak_bisa_dihapus(self):
        p = self.product("Susu"); self.c("POST", "/api/restocks", {"product_id": p["id"], "qty": 1, "supplier": "D"})
        self.assertEqual(self.c("DELETE", f"/api/products/{p['id']}")[0], 409)

    # ---- US-6 pengeluaran
    def test_us6_catat_pengeluaran_dengan_empat_kategori_baku(self):
        for cat in ("Listrik/Air", "Plastik/Kemasan", "Gaji", "Operasional Lainnya"):
            s, d = self.c("POST", "/api/expenses", {"category": cat, "amount": 50000, "date": "2026-11-21", "note": "catatan"})
            self.assertEqual((s, d["category"], d["amount"], d["date"], d["note"]), (201, cat, 50000, "2026-11-21", "catatan"))
        self.assertEqual(self.c("POST", "/api/expenses", {"category": "Listrik", "amount": 1})[0], 400)  # bukan kategori baku

    def test_us6_nominal_dan_tanggal_divalidasi(self):
        base = {"category": "Gaji", "amount": 1000}
        for bad in ({"amount": 0}, {"amount": -5}, {"amount": "abc"}, {"date": "2026-13-40"}):
            self.assertEqual(self.c("POST", "/api/expenses", {**base, **bad})[0], 400)

    def test_us6_pengeluaran_bisa_diubah_dan_dihapus_pemilik(self):
        eid = self.c("POST", "/api/expenses", {"category": "Gaji", "amount": 100000, "date": "2026-11-22"})[1]["id"]
        s, d = self.c("PUT", f"/api/expenses/{eid}", {"amount": 120000, "note": "revisi"})
        self.assertEqual((s, d["amount"], d["note"], d["category"]), (200, 120000, "revisi", "Gaji"))
        self.assertEqual(self.c("DELETE", f"/api/expenses/{eid}")[0], 200)
        self.assertNotIn(eid, [e["id"] for e in self.c("GET", "/api/expenses")[1]])
        self.assertEqual(self.c("DELETE", f"/api/expenses/{eid}")[0], 404)

    def test_us6_kasir_tidak_boleh_mengakses_pengeluaran(self):
        self.assertEqual(self.c("GET", "/api/expenses", tok=self.cashier)[0], 403)
        self.assertEqual(self.c("POST", "/api/expenses", {"category": "Gaji", "amount": 1}, self.cashier)[0], 403)

    # ---- US-7 batas minimum stok dan daftar Perlu Restock
    def test_us7_batas_minimum_per_barang_bisa_ditentukan(self):
        self.assertEqual(self.product("Default")["min_stock"], 5)
        p = self.product("Khusus", min_stock=2); self.assertEqual(p["min_stock"], 2)
        self.assertEqual(self.c("PUT", f"/api/products/{p['id']}", {"min_stock": 8})[1]["min_stock"], 8)
        self.assertEqual(self.c("PUT", f"/api/products/{p['id']}", {"min_stock": -1})[0], 400)

    def test_us7_barang_di_bawah_batas_masuk_daftar_perlu_restock(self):
        low = self.product("Rendah", stock=3, min_stock=5)
        pas = self.product("Pas", stock=5, min_stock=5)   # sama dengan batas = belum "di bawah"
        aman = self.product("Aman", stock=9, min_stock=5)
        off = self.product("Mati", stock=0, min_stock=5); self.c("PUT", f"/api/products/{off['id']}", {"active": False})
        ids = [x["id"] for x in self.c("GET", "/api/low-stock")[1]]
        self.assertIn(low["id"], ids)
        for p in (pas, aman, off): self.assertNotIn(p["id"], ids)

    def test_us7_hilang_dari_daftar_setelah_restock_dan_kasir_ditolak(self):
        p = self.product("Naik", stock=1, min_stock=5)
        self.assertIn(p["id"], [x["id"] for x in self.c("GET", "/api/low-stock")[1]])
        self.c("POST", "/api/restocks", {"product_id": p["id"], "qty": 10, "supplier": "E"})
        self.assertNotIn(p["id"], [x["id"] for x in self.c("GET", "/api/low-stock")[1]])
        self.assertEqual(self.c("GET", "/api/low-stock", tok=self.cashier)[0], 403)

    # ---- US-8 omzet harian
    def sell(self, p, qty, paid=None):
        s, d = self.c("POST", "/api/sales", {"items": [{"product_id": p["id"], "qty": qty}], "paid": paid or p["sell_price"] * qty}, self.cashier)
        self.assertEqual(s, 201); return d

    def test_us8_laporan_harian_sama_persis_dengan_akumulasi_transaksi(self):
        a, b = self.product("LapA", sell=3000, stock=50), self.product("LapB", sell=1500, stock=50)
        before = self.c("GET", "/api/reports/daily")[1]
        sales = [self.sell(a, 2), self.sell(a, 1), self.sell(b, 4)]
        rep = self.c("GET", "/api/reports/daily")[1]
        self.assertEqual(rep["date"], server.today_wib())
        self.assertEqual(rep["omzet"] - before["omzet"], sum(x["total"] for x in sales))   # 9000 + 6000 = 15000
        self.assertEqual(rep["transaction_count"] - before["transaction_count"], 3)
        top = {t["name"]: t["qty"] for t in rep["top_products"]}
        self.assertEqual((top["LapA"], top["LapB"]), (3, 4))
        names = [t["name"] for t in rep["top_products"]]
        self.assertLess(names.index("LapB"), names.index("LapA"))   # urut dari terlaris (4 > 3)

    def test_us8_tanggal_lain_kosong_dan_tanggal_salah_ditolak(self):
        self.assertEqual(self.c("GET", "/api/reports/daily?date=2000-01-01")[1],
                         {"date": "2000-01-01", "omzet": 0, "transaction_count": 0, "top_products": []})
        self.assertEqual(self.c("GET", "/api/reports/daily?date=kemarin")[0], 400)

    def test_us8_kasir_tidak_bisa_membuka_laporan(self):
        self.assertEqual(self.c("GET", "/api/reports/daily", tok=self.cashier)[0], 403)

    # ---- zona waktu WIB dan migrasi database Sprint 1
    def test_waktu_transaksi_memakai_wib(self):
        utc_plus7 = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=7)
        self.assertLess(abs((server.now_wib() - utc_plus7).total_seconds()), 5)
        sale = self.sell(self.product("Wib", stock=5), 1)
        self.assertEqual(sale["created_at"][:10], server.today_wib())

    def test_database_lama_sprint1_dimigrasi_tanpa_kehilangan_data(self):
        path = os.path.join(tempfile.mkdtemp(), "lama.db")
        old = sqlite3.connect(path)
        old.executescript("""CREATE TABLE products(id INTEGER PRIMARY KEY, name TEXT NOT NULL, buy_price INTEGER NOT NULL,
            sell_price INTEGER NOT NULL, unit TEXT NOT NULL DEFAULT 'pcs', stock INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1);
            INSERT INTO products(name,buy_price,sell_price,stock) VALUES('Barang Lama',1000,1500,7);""")
        old.commit(); old.close()
        keep, server.DB_PATH = server.DB_PATH, path
        try:
            server.init_db(); server.init_db()   # dua kali: harus aman diulang
            row = sqlite3.connect(path).execute("SELECT name,stock,min_stock FROM products").fetchall()
            self.assertEqual(row, [("Barang Lama", 7, 5)])
        finally: server.DB_PATH = keep

class Sprint3(unittest.TestCase):
    """US-9 sampai US-14. Memakai database tersendiri."""
    PORT3 = 8767

    @classmethod
    def setUpClass(cls):
        cls.old_db = server.DB_PATH
        server.DB_PATH = os.path.join(tempfile.mkdtemp(), "sprint3.db")
        cls.srv = server.make_server(cls.PORT3)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.owner, cls.cashier = cls.login("pemilik", "pemilik123"), cls.login("kasir", "kasir123")

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); server.DB_PATH = cls.old_db

    @classmethod
    def call(cls, method, path, body=None, token=None):
        global URL
        old, URL = URL, f"http://localhost:{cls.PORT3}"
        try: return call(method, path, body, token)
        finally: URL = old

    @classmethod
    def login(cls, u, pw): return cls.call("POST", "/api/login", {"username": u, "password": pw})[1]["token"]

    def c(self, method, path, body=None, tok=None): return self.call(method, path, body, tok or self.owner)

    def raw(self, path, tok=None):
        req = urllib.request.Request(f"http://localhost:{self.PORT3}{path}", headers={"Authorization": "Bearer " + (tok or self.owner)})
        try:
            with urllib.request.urlopen(req) as r: return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e: return e.code, dict(e.headers), e.read()

    def product(self, name, buy=1000, sell=3000, stock=20, **extra):
        s, d = self.c("POST", "/api/products", {"name": name, "buy_price": buy, "sell_price": sell, "stock": stock, **extra}); self.assertEqual(s, 201); return d

    def stock(self, pid): return next(p["stock"] for p in self.c("GET", "/api/products")[1] if p["id"] == pid)

    def sell(self, p, qty, kasbon=None, tok=None):
        body = {"items": [{"product_id": p["id"], "qty": qty}], "paid": p["sell_price"] * qty}
        if kasbon: body.update(method="kasbon", customer_name=kasbon)
        s, d = self.c("POST", "/api/sales", body, tok or self.cashier); self.assertEqual(s, 201, d); return d

    def customer(self, name): return next((x for x in self.c("GET", "/api/customers", tok=self.cashier)[1] if x["name"].lower() == name.lower()), None)

    def daily(self): return self.c("GET", "/api/reports/daily")[1]

    # ---- US-9 kasbon
    def test_us9_transaksi_kasbon_masuk_daftar_pelanggan_berutang(self):
        a, b = self.product("KasA", sell=3000), self.product("KasB", sell=1500)
        s, d = self.c("POST", "/api/sales", {"items": [{"product_id": a["id"], "qty": 2}, {"product_id": b["id"], "qty": 2}], "method": "kasbon", "customer_name": "Bu Aminah"}, self.cashier)
        self.assertEqual((s, d["method"], d["customer_name"], d["total"], d["paid"], d["change_amount"]), (201, "Kasbon", "Bu Aminah", 9000, 0, 0))
        self.assertEqual((self.stock(a["id"]), self.stock(b["id"])), (18, 18))   # stok tetap berkurang
        cu = self.customer("Bu Aminah")
        self.assertEqual((cu["balance"], [(e["kind"], e["amount"]) for e in cu["entries"]]), (9000, [("debt", 9000)]))

    def test_us9_nama_pelanggan_sama_digabung_dan_wajib_diisi(self):
        p = self.product("KasC")
        self.sell(p, 1, kasbon="Pak Joko"); self.sell(p, 2, kasbon="pak joko")
        self.assertEqual(len([x for x in self.c("GET", "/api/customers")[1] if x["name"].lower() == "pak joko"]), 1)
        self.assertEqual(self.customer("Pak Joko")["balance"], 9000)
        s, d = self.c("POST", "/api/sales", {"items": [{"product_id": p["id"], "qty": 1}], "method": "kasbon", "customer_name": "  "}, self.cashier)
        self.assertEqual(s, 400); self.assertIn("pelanggan", d["error"])

    def test_us9_cicilan_dan_pelunasan_memperbarui_sisa_utang(self):
        p = self.product("KasD"); self.sell(p, 4, kasbon="Bu Cicil")   # utang 12000
        cid = self.customer("Bu Cicil")["id"]
        s, d = self.c("POST", f"/api/customers/{cid}/payments", {"amount": 5000}, self.cashier)
        self.assertEqual((s, d["balance"], d["entries"][-1]["label"]), (201, 7000, "Bayar cicilan"))
        s, d = self.c("POST", f"/api/customers/{cid}/payments", {"amount": 7000}, self.cashier)
        self.assertEqual((s, d["balance"], d["entries"][-1]["label"]), (201, 0, "Pelunasan"))

    def test_us9_pembayaran_melebihi_utang_atau_tidak_valid_ditolak(self):
        p = self.product("KasE"); self.sell(p, 1, kasbon="Bu Lebih"); cid = self.customer("Bu Lebih")["id"]
        self.assertEqual(self.c("POST", f"/api/customers/{cid}/payments", {"amount": 3001}, self.cashier)[0], 409)
        self.assertEqual(self.c("POST", f"/api/customers/{cid}/payments", {"amount": 0}, self.cashier)[0], 400)
        self.assertEqual(self.c("POST", "/api/customers/99999/payments", {"amount": 1}, self.cashier)[0], 404)
        self.assertEqual(self.customer("Bu Lebih")["balance"], 3000)
        self.assertEqual(self.call("GET", "/api/customers")[0], 401)   # tanpa login ditolak

    def test_us9_kasbon_dihitung_sebagai_penjualan(self):
        p = self.product("KasF", sell=2000); before = self.daily()
        self.sell(p, 3, kasbon="Bu Omzet")
        after = self.daily(); self.assertEqual((after["omzet"] - before["omzet"], after["transaction_count"] - before["transaction_count"]), (6000, 1))

    # ---- US-10 laba bersih
    def test_us10_rumus_laba_bersih_per_minggu_dan_bulan(self):
        w0, m0 = (self.c("GET", f"/api/reports/profit?period={x}")[1] for x in ("week", "month"))
        p = self.product("Laba", buy=1000, sell=3000)
        self.sell(p, 4)                                                       # penjualan 12000, modal 4000
        self.c("PUT", f"/api/products/{p['id']}", {"buy_price": 5000})        # harga beli berubah SESUDAH jual: modal lama tetap
        self.c("POST", "/api/expenses", {"category": "Gaji", "amount": 2000})
        self.c("POST", "/api/expenses", {"category": "Gaji", "amount": 777, "date": "2000-01-01"})   # di luar periode
        for per, base in (("week", w0), ("month", m0)):
            r = self.c("GET", f"/api/reports/profit?period={per}")[1]
            self.assertEqual((r["sales"] - base["sales"], r["cost"] - base["cost"], r["expenses"] - base["expenses"], r["profit"] - base["profit"]), (12000, 4000, 2000, 6000))
            self.assertEqual(r["profit"], r["sales"] - r["cost"] - r["expenses"])

    def test_us10_batas_periode_minggu_dan_bulan(self):
        g = lambda per, d: self.c("GET", f"/api/reports/profit?period={per}&date={d}")[1]
        self.assertEqual((g("week", "2026-11-25")["start"], g("week", "2026-11-25")["end"]), ("2026-11-23", "2026-11-29"))   # Senin-Minggu
        self.assertEqual((g("week", "2026-11-23")["start"], g("week", "2026-11-29")["start"]), ("2026-11-23", "2026-11-23"))
        self.assertEqual((g("month", "2026-12-15")["start"], g("month", "2026-12-15")["end"]), ("2026-12-01", "2026-12-31"))
        self.assertEqual(g("month", "2028-02-10")["end"], "2028-02-29")                                                       # tahun kabisat
        self.assertEqual(self.c("GET", "/api/reports/profit?period=tahun")[0], 400)
        self.assertEqual(self.c("GET", "/api/reports/profit", tok=self.cashier)[0], 403)

    # ---- US-11 riwayat dan pembatalan
    def test_us11_riwayat_bisa_dicari_per_tanggal(self):
        p = self.product("Riw"); sale = self.sell(p, 2)
        today = server.today_wib()
        rows = self.c("GET", f"/api/sales?date={today}")[1]
        row = next(r for r in rows if r["id"] == sale["id"])
        self.assertEqual((row["status"], row["method"], row["total"], [(i["name"], i["qty"]) for i in row["items"]]), ("sah", "Tunai", 6000, [("Riw", 2)]))
        self.assertEqual(self.c("GET", "/api/sales?date=2000-01-01")[1], [])
        self.assertEqual(self.c("GET", "/api/sales", tok=self.cashier)[0], 403)

    def test_us11_pembatalan_mengembalikan_stok_dan_mengurangi_omzet(self):
        p = self.product("Batal"); sale = self.sell(p, 5); before = self.daily()
        self.assertEqual(self.stock(p["id"]), 15)
        self.assertEqual(self.c("POST", f"/api/sales/{sale['id']}/cancel", {"reason": "  "})[0], 400)      # alasan wajib
        s, d = self.c("POST", f"/api/sales/{sale['id']}/cancel", {"reason": "Salah input jumlah"})
        self.assertEqual((s, d["status"], d["cancel_reason"]), (200, "batal", "Salah input jumlah"))
        self.assertEqual(self.stock(p["id"]), 20)
        after = self.daily(); self.assertEqual((before["omzet"] - after["omzet"], before["transaction_count"] - after["transaction_count"]), (15000, 1))
        self.assertEqual(self.c("POST", f"/api/sales/{sale['id']}/cancel", {"reason": "lagi"})[0], 409)      # tidak bisa dua kali
        self.assertEqual(self.stock(p["id"]), 20)

    def test_us11_hanya_pemilik_boleh_membatalkan(self):
        sale = self.sell(self.product("BatalK"), 1)
        self.assertEqual(self.c("POST", f"/api/sales/{sale['id']}/cancel", {"reason": "x"}, self.cashier)[0], 403)
        self.assertEqual(self.c("POST", "/api/sales/99999/cancel", {"reason": "x"})[0], 404)

    def test_us11_batal_kasbon_membersihkan_utang_pelanggan(self):
        p = self.product("BatalKas"); sale = self.sell(p, 2, kasbon="Bu Batal")
        self.assertEqual(self.customer("Bu Batal")["balance"], 6000)
        self.assertEqual(self.c("POST", f"/api/sales/{sale['id']}/cancel", {"reason": "Salah orang"})[0], 200)
        cu = self.customer("Bu Batal"); self.assertEqual((cu["balance"], cu["entries"]), (0, []))
        self.assertEqual(self.stock(p["id"]), 20)

    def test_us11_batal_kasbon_ditolak_jika_pelanggan_sudah_membayar(self):
        p = self.product("BatalKas2"); sale = self.sell(p, 2, kasbon="Pak Bayar")            # utang 6000
        self.c("POST", f"/api/customers/{self.customer('Pak Bayar')['id']}/payments", {"amount": 4000}, self.cashier)
        s, d = self.c("POST", f"/api/sales/{sale['id']}/cancel", {"reason": "coba"})
        self.assertEqual(s, 409); self.assertIn("sudah membayar", d["error"])
        self.assertEqual((self.stock(p["id"]), self.customer("Pak Bayar")["balance"]), (18, 2000))   # tidak ada yang berubah
        self.assertEqual(next(r for r in self.c("GET", f"/api/sales?date={server.today_wib()}")[1] if r["id"] == sale["id"])["status"], "sah")

    # ---- US-12 opname stok dan barang rusak
    def test_us12_opname_menghitung_selisih_menyesuaikan_stok_dan_menyimpan_riwayat(self):
        a, b, c3 = self.product("OpA", stock=10), self.product("OpB", stock=10), self.product("OpC", stock=10)
        s, d = self.c("POST", "/api/stocktakes", {"items": [{"product_id": a["id"], "physical": 7}, {"product_id": b["id"], "physical": 10}, {"product_id": c3["id"], "physical": 12}]})
        self.assertEqual((s, d["unchanged"]), (201, 1))
        got = {x["product_name"]: (x["before_qty"], x["after_qty"], x["diff"], x["kind"]) for x in d["adjusted"]}
        self.assertEqual(got, {"OpA": (10, 7, -3, "opname"), "OpC": (10, 12, 2, "opname")})
        self.assertEqual((self.stock(a["id"]), self.stock(b["id"]), self.stock(c3["id"])), (7, 10, 12))
        hist = self.c("GET", "/api/adjustments?kind=opname")[1]
        self.assertIn(("OpA", -3), [(x["product_name"], x["diff"]) for x in hist])

    def test_us12_opname_semua_atau_tidak_sama_sekali_dan_validasi(self):
        a = self.product("OpD", stock=10)
        self.assertEqual(self.c("POST", "/api/stocktakes", {"items": [{"product_id": a["id"], "physical": 3}, {"product_id": 99999, "physical": 1}]})[0], 404)
        self.assertEqual(self.stock(a["id"]), 10)
        for bad in ([{"product_id": a["id"], "physical": -1}], [{"product_id": a["id"], "physical": "x"}], [{"product_id": a["id"], "physical": 1}] * 2, []):
            self.assertEqual(self.c("POST", "/api/stocktakes", {"items": bad})[0], 400)
        self.assertEqual(self.c("POST", "/api/stocktakes", {"items": [{"product_id": a["id"], "physical": 1}]}, self.cashier)[0], 403)

    def test_us12_barang_rusak_atau_dipakai_sendiri_mengurangi_stok(self):
        p = self.product("Rusak", stock=10)
        s, d = self.c("POST", "/api/writeoffs", {"product_id": p["id"], "qty": 4, "reason": "Rusak"})
        self.assertEqual((s, d["kind"], d["diff"], d["reason"], d["before_qty"], d["after_qty"]), (201, "rusak", -4, "Rusak", 10, 6))
        self.assertEqual(self.stock(p["id"]), 6)
        self.assertEqual(self.c("POST", "/api/writeoffs", {"product_id": p["id"], "qty": 7, "reason": "Susut"})[0], 409)   # melebihi stok
        self.assertEqual(self.c("POST", "/api/writeoffs", {"product_id": p["id"], "qty": 1, "reason": "Iseng"})[0], 400)
        self.assertEqual(self.c("POST", "/api/writeoffs", {"product_id": p["id"], "qty": 0, "reason": "Rusak"})[0], 400)
        self.assertEqual(self.c("POST", "/api/writeoffs", {"product_id": p["id"], "qty": 1, "reason": "Rusak"}, self.cashier)[0], 403)
        self.assertEqual(self.stock(p["id"]), 6)
        self.assertIn("Rusak", [x["product_name"] for x in self.c("GET", "/api/adjustments?kind=rusak")[1]])

    # ---- US-13 utang supplier
    def restock(self, p, **extra):
        return self.c("POST", "/api/restocks", {"product_id": p["id"], "qty": 5, "buy_price": 2000, "supplier": "Toko Utang", **extra})

    def test_us13_barang_belum_dibayar_butuh_jatuh_tempo_dan_masuk_daftar_utang(self):
        p = self.product("Utang", stock=1)
        self.assertEqual(self.restock(p, paid=False)[0], 400)                                       # tanpa jatuh tempo
        self.assertEqual(self.restock(p, paid=False, date="2026-11-20", due_date="2026-11-10")[0], 400)   # jatuh tempo sebelum tanggal masuk
        s, d = self.restock(p, paid=False, date="2999-01-01", due_date="2999-01-31")
        self.assertEqual((s, d["paid"], d["due_date"]), (201, 0, "2999-01-31"))
        self.assertEqual(self.stock(p["id"]), 6)                                                    # stok tetap bertambah
        row = next(x for x in self.c("GET", "/api/supplier-debts")[1] if x["id"] == d["id"])
        self.assertEqual((row["status"], row["total"], row["supplier"], row["paid"]), ("Belum dibayar", 10000, "Toko Utang", False))

    def test_us13_status_jatuh_tempo_dan_lunas(self):
        p = self.product("Utang2", stock=0)
        late = self.restock(p, paid=False, date="2000-01-01", due_date="2000-01-10")[1]
        self.assertEqual(next(x for x in self.c("GET", "/api/supplier-debts")[1] if x["id"] == late["id"])["status"], "Jatuh tempo")
        s, d = self.c("POST", f"/api/restocks/{late['id']}/pay", {})
        self.assertEqual((s, d["status"], d["paid"], d["paid_date"]), (200, "Lunas", True, server.today_wib()))
        self.assertEqual(self.c("POST", f"/api/restocks/{late['id']}/pay", {})[0], 409)             # sudah lunas
        self.assertEqual(self.c("POST", "/api/restocks/99999/pay", {})[0], 404)
        self.assertEqual(self.c("POST", f"/api/restocks/{late['id']}/pay", {}, self.cashier)[0], 403)

    def test_us13_barang_yang_dibayar_langsung_tidak_masuk_daftar_utang(self):
        p = self.product("Utang3"); paid = self.restock(p)[1]
        self.assertNotIn(paid["id"], [x["id"] for x in self.c("GET", "/api/supplier-debts")[1]])
        self.assertEqual(self.c("POST", f"/api/restocks/{paid['id']}/pay", {})[0], 409)
        self.assertEqual(self.c("GET", "/api/supplier-debts", tok=self.cashier)[0], 403)

    def test_us13_daftar_utang_belum_lunas_ada_di_atas(self):
        p = self.product("Utang4"); a = self.restock(p, paid=False, date="2000-02-01", due_date="2000-02-02")[1]
        self.c("POST", f"/api/restocks/{a['id']}/pay", {}); b = self.restock(p, paid=False, date="2000-03-01", due_date="2000-03-02")[1]
        ids = [x["id"] for x in self.c("GET", "/api/supplier-debts")[1]]; self.assertLess(ids.index(b["id"]), ids.index(a["id"]))

    # ---- US-14 unduh laporan
    @staticmethod
    def xlsx_rows(data):  # isi sheet Excel sebagai daftar baris; angka -> int, teks -> str
        root = ET.fromstring(zipfile.ZipFile(io.BytesIO(data)).read("xl/worksheets/sheet1.xml")); ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        return [[int(c.find("m:v", ns).text) if c.find("m:v", ns) is not None else c.find("m:is/m:t", ns).text for c in row.iterfind("m:c", ns)] for row in root.iterfind(".//m:row", ns)]

    def xlsx(self, data):
        rows = self.xlsx_rows(data)
        return [v for r in rows for v in r if isinstance(v, int)], [v for r in rows for v in r if isinstance(v, str)]

    def test_us14_laporan_penjualan_pdf_dan_excel_sama_dengan_data_di_aplikasi(self):
        p = self.product("Unduh Satu", sell=2500); self.sell(p, 3)
        rep, day = self.daily(), server.today_wib()
        s, h, pdf = self.raw(f"/api/reports/export?type=sales&format=pdf&date={day}")
        self.assertEqual((s, h["Content-Type"]), (200, "application/pdf")); self.assertIn(f"laporan-penjualan-{day}.pdf", h["Content-Disposition"])
        self.assertTrue(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"))
        self.assertIn(server.rupiah(rep["omzet"]).encode(), pdf); self.assertIn(b"Unduh Satu", pdf)
        s, h, xl = self.raw(f"/api/reports/export?type=sales&format=xlsx&date={day}")
        self.assertEqual((s, h["Content-Type"]), (200, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
        nums, texts = self.xlsx(xl)
        self.assertIn(rep["omzet"], nums); self.assertIn(rep["transaction_count"], nums); self.assertIn("Unduh Satu", texts)
        table = [(r[1], r[2]) for r in self.xlsx_rows(xl) if len(r) == 3 and isinstance(r[0], int)]
        self.assertEqual(table, [(t["name"], t["qty"]) for t in rep["top_products"]])   # tabel produk terlaris persis sama, urutan sama

    def test_us14_laporan_laba_rugi_pdf_dan_excel_sama_dengan_data_di_aplikasi(self):
        p = self.product("Unduh Dua", buy=1000, sell=3000); self.sell(p, 2); self.c("POST", "/api/expenses", {"category": "Plastik/Kemasan", "amount": 1500})
        r = self.c("GET", "/api/reports/profit?period=month")[1]
        s, h, pdf = self.raw("/api/reports/export?type=profit&format=pdf&period=month")
        self.assertEqual(s, 200); self.assertIn("laba-rugi-month", h["Content-Disposition"])
        for v in (r["sales"], r["cost"], r["expenses"], r["profit"]): self.assertIn(server.rupiah(v).encode(), pdf)
        nums, texts = self.xlsx(self.raw("/api/reports/export?type=profit&format=xlsx&period=month")[2])
        self.assertEqual(nums, [r["sales"], r["cost"], r["expenses"], r["profit"]])
        self.assertIn("Laporan Laba Rugi Bulanan", texts)

    def test_us14_jenis_format_dan_akses_divalidasi(self):
        self.assertEqual(self.raw("/api/reports/export?type=apa&format=pdf")[0], 400)
        self.assertEqual(self.raw("/api/reports/export?type=sales&format=docx")[0], 400)
        self.assertEqual(self.raw("/api/reports/export?type=profit&format=pdf&period=tahun")[0], 400)
        self.assertEqual(self.raw("/api/reports/export?type=sales&format=pdf", self.cashier)[0], 403)

    def test_us14_laporan_tanggal_tanpa_penjualan_tetap_menghasilkan_file(self):
        s, h, pdf = self.raw("/api/reports/export?type=sales&format=pdf&date=2000-01-01")
        self.assertEqual(s, 200); self.assertIn(b"Tidak ada penjualan pada tanggal ini.", pdf); self.assertIn(b"1 Januari 2000", pdf)

    # ---- migrasi database Sprint 2 -> final
    def test_database_sprint2_dimigrasi_tanpa_kehilangan_data(self):
        path = os.path.join(tempfile.mkdtemp(), "sprint2.db")
        old = sqlite3.connect(path)
        old.executescript("""CREATE TABLE transactions(id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, cashier_id INTEGER NOT NULL, cashier_name TEXT NOT NULL,
              total INTEGER NOT NULL, paid INTEGER NOT NULL, change_amount INTEGER NOT NULL);
            INSERT INTO transactions VALUES(1,'2026-11-20T10:00:00',2,'Kasir',9000,10000,1000);
            CREATE TABLE restocks(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL, product_name TEXT NOT NULL, qty INTEGER NOT NULL, buy_price INTEGER NOT NULL,
              supplier TEXT NOT NULL, date TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
            INSERT INTO restocks VALUES(1,1,'Gula',5,2000,'Toko A','2026-11-20','2026-11-20T09:00:00','Pemilik Kios');""")
        old.commit(); old.close()
        keep, server.DB_PATH = server.DB_PATH, path
        try:
            server.init_db(); server.init_db()
            db = sqlite3.connect(path)
            self.assertEqual(db.execute("SELECT total,method,status,customer_id FROM transactions").fetchall(), [(9000, "Tunai", "sah", None)])
            self.assertEqual(db.execute("SELECT qty,paid,due_date,paid_date FROM restocks").fetchall(), [(5, 1, None, None)])
        finally: server.DB_PATH = keep

class StaticFiles(unittest.TestCase):
    """Penyajian tampilan hasil build (index.html + assets/) untuk aplikasi desktop, termasuk penjagaan keamanan path."""
    PORT4 = 8768

    @classmethod
    def setUpClass(cls):
        cls.old = (server.DB_PATH, server.INDEX, server.WEB_DIR)
        web = os.path.realpath(tempfile.mkdtemp())
        os.makedirs(os.path.join(web, "assets"))
        for name, body in (("index.html", "<html>TAMPILAN</html>"), ("assets/app-1.js", "console.log(1)"), ("assets/app-1.css", "body{}"), ("rahasia.txt", "x")):
            open(os.path.join(web, name), "w").write(body)
        server.DB_PATH = os.path.join(tempfile.mkdtemp(), "static.db"); server.INDEX = os.path.join(web, "index.html"); server.WEB_DIR = web
        cls.srv = server.make_server(cls.PORT4)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); server.DB_PATH, server.INDEX, server.WEB_DIR = cls.old

    def get(self, path):
        import http.client
        c = http.client.HTTPConnection("localhost", self.PORT4); c.request("GET", path); r = c.getresponse(); body = r.read(); c.close()
        return r.status, r.getheader("Content-Type"), body

    def test_halaman_utama_dan_aset_disajikan_dengan_tipe_yang_benar(self):
        self.assertEqual(self.get("/")[0:3:2], (200, b"<html>TAMPILAN</html>"))
        s, ct, body = self.get("/assets/app-1.js"); self.assertEqual((s, ct, body), (200, "text/javascript; charset=utf-8", b"console.log(1)"))
        s, ct, _ = self.get("/assets/app-1.css"); self.assertEqual((s, ct), (200, "text/css; charset=utf-8"))

    def test_berkas_tidak_ada_dan_path_berbahaya_ditolak(self):
        self.assertEqual(self.get("/assets/tidak-ada.js")[0], 404)
        for bad in ("/../backend/server.py", "/%2e%2e/backend/server.py", "/..%2Fbackend%2Fserver.py", "/assets/../../backend/server.py", "/assets/..\\..\\backend\\server.py", "/assets"):
            s, _, body = self.get(bad)
            self.assertEqual(s, 404, bad); self.assertNotIn(b"ThreadingHTTPServer", body)

    def test_api_tetap_berjalan_dan_api_tidak_dikenal_404(self):
        s, ct, body = self.get("/api/tidak-ada"); self.assertEqual(s, 404); self.assertIn("json", ct)

class PhoneConnection(unittest.TestCase):
    """Koneksi aplikasi HP: cek alamat server (ping) dan alamat laptop yang ditampilkan untuk pemilik."""
    PORT5 = 8769

    @classmethod
    def setUpClass(cls):
        cls.old_db = server.DB_PATH; server.DB_PATH = os.path.join(tempfile.mkdtemp(), "hp.db")
        cls.srv = server.make_server(cls.PORT5)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); server.DB_PATH = cls.old_db

    def c(self, path, tok=None):
        global URL
        old, URL = URL, f"http://localhost:{self.PORT5}"
        try: return call("GET", path, None, tok)
        finally: URL = old

    def login(self, u, pw):
        global URL
        old, URL = URL, f"http://localhost:{self.PORT5}"
        try: return call("POST", "/api/login", {"username": u, "password": pw})[1]["token"]
        finally: URL = old

    def test_ping_publik_dan_mengenali_warungku(self):
        s, d = self.c("/api/ping")   # tanpa login
        self.assertEqual((s, d["ok"], d["app"]), (200, True, "WarungKu")); self.assertTrue(d["version"])

    def test_alamat_server_hanya_untuk_pemilik_dan_memakai_port_yang_benar(self):
        s, d = self.c("/api/server-info", self.login("pemilik", "pemilik123"))
        self.assertEqual((s, d["port"]), (200, self.PORT5))
        self.assertTrue(all(a.startswith("http://") and a.endswith(f":{self.PORT5}") and "127.0.0.1" not in a for a in d["addresses"]))
        self.assertEqual(self.c("/api/server-info", self.login("kasir", "kasir123"))[0], 403)
        self.assertEqual(self.c("/api/server-info")[0], 401)

    def test_daftar_alamat_laptop_tidak_memuat_loopback(self):
        self.assertFalse([ip for ip in server.lan_ips() if ip.startswith(("127.", "169.254."))])

if __name__ == "__main__":
    unittest.main(verbosity=2)
