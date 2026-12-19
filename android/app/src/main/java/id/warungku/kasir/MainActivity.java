package id.warungku.kasir;

import android.app.Activity;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.MalformedURLException;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * WarungKu untuk HP. Aplikasi ini hanya "jendela" ke server WarungKu yang berjalan di laptop kios:
 * tampilan dan data semuanya datang dari server, jadi pemilik dan kasir memakai database yang sama.
 */
public class MainActivity extends Activity {

    private static final String CONNECT_PAGE = "file:///android_asset/connect.html";
    private static final String PREF_SERVER = "server";

    private WebView web;
    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences("warungku", MODE_PRIVATE);

        web = new WebView(this);
        setContentView(web);

        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setSupportZoom(false);

        web.addJavascriptInterface(new Bridge(), "WarungKuAndroid");
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                // Server tidak terjangkau (laptop mati, beda WiFi, alamat berubah): kembali ke layar alamat server
                if (request.isForMainFrame() && !request.getUrl().toString().startsWith("file:")) {
                    showConnect("Tidak bisa terhubung ke server. Pastikan laptop menyala, aplikasi WarungKu di laptop terbuka, "
                            + "dan HP memakai WiFi yang sama dengan laptop.");
                }
            }
        });

        String server = prefs.getString(PREF_SERVER, "");
        if (server.isEmpty()) {
            showConnect(null);
        } else {
            web.loadUrl(server);
        }
    }

    /** Menampilkan layar "Hubungkan ke server" (harus dipanggil dari thread utama). */
    private void showConnect(String error) {
        String url = CONNECT_PAGE + "?saved=" + Uri.encode(prefs.getString(PREF_SERVER, ""));
        if (error != null) {
            url += "&error=" + Uri.encode(error);
        }
        web.loadUrl(url);
    }

    /** Merapikan alamat yang diketik pengguna. Tanpa nomor port dipakai 8000 (port bawaan server WarungKu). */
    static String normalize(String raw) {
        String v = raw == null ? "" : raw.trim();
        if (v.isEmpty()) {
            return "";
        }
        if (!v.startsWith("http://") && !v.startsWith("https://")) {
            v = "http://" + v;
        }
        while (v.endsWith("/")) {
            v = v.substring(0, v.length() - 1);
        }
        String host = v.replaceFirst("^https?://", "");
        if (v.startsWith("http://") && !host.contains(":") && !host.contains("/")) {
            v = v + ":8000";
        }
        return v;
    }

    /** Memeriksa bahwa alamat benar-benar server WarungKu. Mengembalikan null jika berhasil, atau pesan kesalahan. */
    static String check(String url) {
        if (url.isEmpty()) {
            return "Isi alamat server dulu.";
        }
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(url + "/api/ping").openConnection();
            conn.setConnectTimeout(4000);
            conn.setReadTimeout(4000);
            int code = conn.getResponseCode();
            if (code != 200) {
                return "Alamat ini bukan server WarungKu (kode " + code + ").";
            }
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[1024];
            try (InputStream in = conn.getInputStream()) {
                int n;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                }
            }
            JSONObject json = new JSONObject(new String(out.toByteArray(), StandardCharsets.UTF_8));
            if (!"WarungKu".equals(json.optString("app"))) {
                return "Alamat ini bukan server WarungKu.";
            }
            return null;
        } catch (MalformedURLException e) {
            return "Format alamat tidak benar. Contoh: 192.168.1.10:8000";
        } catch (SocketTimeoutException e) {
            return "Server tidak merespons. Pastikan aplikasi WarungKu di laptop terbuka dan HP memakai WiFi yang sama. "
                    + "Jika masih gagal, izinkan WarungKu di Windows Firewall (jaringan pribadi).";
        } catch (IOException e) {
            return "Tidak bisa terhubung ke server. Periksa alamat, WiFi, dan pastikan aplikasi WarungKu di laptop terbuka.";
        } catch (JSONException e) {
            return "Alamat ini bukan server WarungKu.";
        } finally {
            if (conn != null) {
                conn.disconnect();
            }
        }
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private void openFile(Uri uri, String mime) {
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(uri, mime);
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(intent);
        } catch (Exception ignored) {
            // Tidak ada aplikasi pembuka file; laporan tetap tersimpan di folder Download.
        }
    }

    /** Objek "WarungKuAndroid" yang bisa dipanggil dari halaman web. */
    private class Bridge {

        @JavascriptInterface
        public String getServer() {
            return prefs.getString(PREF_SERVER, "");
        }

        @JavascriptInterface
        public void changeServer() {
            runOnUiThread(() -> showConnect(null));
        }

        @JavascriptInterface
        public void connect(String raw) {
            new Thread(() -> {
                final String url = normalize(raw);
                final String error = check(url);
                runOnUiThread(() -> {
                    if (error == null) {
                        prefs.edit().putString(PREF_SERVER, url).apply();
                        web.loadUrl(url);
                    } else {
                        web.evaluateJavascript("onConnectResult(false," + JSONObject.quote(error) + ")", null);
                    }
                });
            }).start();
        }

        /** Menyimpan laporan (PDF/Excel) ke folder Download. WebView tidak bisa mengunduh file dari blob. */
        @JavascriptInterface
        public void saveFile(String name, String mime, String base64) {
            try {
                byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
                final String safeName = name.replaceAll("[^A-Za-z0-9._-]", "_");
                ContentValues values = new ContentValues();
                values.put(MediaStore.Downloads.DISPLAY_NAME, safeName);
                values.put(MediaStore.Downloads.MIME_TYPE, mime);
                values.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
                final Uri uri = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                if (uri == null) {
                    throw new IOException("file tidak bisa dibuat");
                }
                try (OutputStream os = getContentResolver().openOutputStream(uri)) {
                    os.write(bytes);
                }
                runOnUiThread(() -> {
                    toast("Laporan tersimpan di folder Download: " + safeName);
                    openFile(uri, mime);
                });
            } catch (Exception e) {
                final String message = e.getMessage();
                runOnUiThread(() -> toast("Gagal menyimpan laporan: " + message));
            }
        }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) {
            web.goBack();
        } else {
            moveTaskToBack(true); // tetap hidup di latar belakang supaya login dan keranjang tidak hilang
        }
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }
}
