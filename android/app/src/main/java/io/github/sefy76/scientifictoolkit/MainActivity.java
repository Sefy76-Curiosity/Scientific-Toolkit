package io.github.sefy76.scientifictoolkit;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.util.Log;
import android.view.Gravity;
import android.webkit.GeolocationPermissions;
import android.webkit.JavascriptInterface;
import android.webkit.MimeTypeMap;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.TextView;
import android.widget.Toast;

import androidx.core.content.FileProvider;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;

import org.json.JSONArray;
import org.json.JSONException;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Scanner;
import java.util.concurrent.SynchronousQueue;

/** One screen: the Toolkit's phone page in a WebView, answered by the Toolkit's own Python code inside this app. */
public class MainActivity extends Activity {
    private static final String TAG = "Toolkit";
    private static final int PICK = 1, SAVE = 2, LOCATION = 3;
    private AlertDialog question;                    // the question from Python that is on screen
    private static MainActivity current;             // the screen that dialogs from Python belong to
    private static PyObject server;                  // lives as long as the process

    private WebView web;
    private String url;
    private ValueCallback<Uri[]> pickDone;
    private Uri photo;
    private File toSave;
    private GeolocationPermissions.Callback locationDone;
    private String locationFor;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        current = this;
        TextView wait = new TextView(this);
        wait.setText("Starting the Toolkit\u2026\n\nThe first start after an installation takes longer.");
        wait.setGravity(Gravity.CENTER);
        wait.setPadding(48, 48, 48, 48);
        setContentView(wait);
        new Thread(() -> {
            try {
                PyObject s = startPython();
                String address = s.get("url").toString();
                runOnUiThread(() -> { if (!isDestroyed()) openPage(address); });
            } catch (Throwable e) {
                Log.e(TAG, "start", e);
                runOnUiThread(() -> { wait.setText("The Toolkit could not start.\n\n" + e.getMessage()); wait.setTextIsSelectable(true); });
            }
        }, "start").start();
    }

    private PyObject startPython() throws IOException {
        synchronized (MainActivity.class) {
            if (server != null) return server;
            String stamp;
            try (InputStream in = getAssets().open("toolkit.stamp"); Scanner sc = new Scanner(in)) { stamp = sc.next(); }
            File zip = new File(getCacheDir(), "toolkit.zip");
            try (InputStream in = getAssets().open("toolkit.zip"); OutputStream out = new FileOutputStream(zip)) { copy(in, out); }
            server = Python.getInstance().getModule("phone.boot").callAttr("start_android",
                    zip.getPath(), stamp, getFilesDir().getPath(), getCacheDir().getPath(), new Bridge());
            zip.delete();
            return server;
        }
    }

    private static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] b = new byte[1 << 16];
        for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
    }

    // ------------------------------------------------------------------------------------------------ the page
    private void openPage(String address) {
        url = address;
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setGeolocationEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setUseWideViewPort(true);                  // the page's desktop view asks for a wider page
        s.setLoadWithOverviewMode(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setTextZoom(100);                          // the page has its own layout; large system fonts break its table
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);
        web.setBackgroundColor(0xff222222);
        web.addJavascriptInterface(new PageInterface(), "TkAndroid");
        web.setWebViewClient(new PageClient());
        web.setWebChromeClient(new PageChrome());
        setContentView(web);
        web.loadUrl(url);
    }

    private class PageClient extends WebViewClient {
        /** The page holds the access token, so it comes from Python directly and is never sent over the local port. */
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
            if (!r.isForMainFrame()) return null;
            if (!r.getUrl().toString().equals(url)) return new WebResourceResponse("text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
            byte[] page = server.callAttr("page").toString().getBytes(StandardCharsets.UTF_8);
            return new WebResourceResponse("text/html", "utf-8", new ByteArrayInputStream(page));
        }

        /** Links to makers' pages and help open in the browser; this WebView only ever shows the Toolkit. */
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            if (r.getUrl().toString().equals(url)) return false;
            openOutside(r.getUrl());
            return true;
        }

        @Override
        public boolean onRenderProcessGone(WebView v, android.webkit.RenderProcessGoneDetail d) {
            web = null;                              // Android took the page's memory: build the page again, the table is in Python
            v.destroy();
            openPage(url);
            return true;
        }
    }

    private void openOutside(Uri u) {
        if (!"https".equals(u.getScheme()) && !"http".equals(u.getScheme())) return;
        try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (ActivityNotFoundException e) { toast("No browser is installed"); }
    }

    private class PageChrome extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> done, FileChooserParams p) {
            if (pickDone != null) pickDone.onReceiveValue(null);
            pickDone = done;
            Intent i = p.isCaptureEnabled() ? camera() : null;
            if (i == null) {
                i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE);
                String[] a = p.getAcceptTypes();     // file name endings are not types: show all files for those
                i.setType(a.length == 1 && a[0].contains("/") && !a[0].contains(",") ? a[0] : "*/*");
                i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
            }
            try {
                startActivityForResult(i, PICK);
            } catch (ActivityNotFoundException e) {
                pickDone = null;
                photo = null;
                toast("This phone has no app for that");
                return false;
            }
            return true;
        }

        @Override
        public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback done) {
            if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) {
                done.invoke(origin, true, false);
                return;
            }
            locationDone = done;
            locationFor = origin;
            requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION}, LOCATION);
        }

        @Override
        public boolean onConsoleMessage(android.webkit.ConsoleMessage m) {
            Log.i(TAG, "page: " + m.message() + " (line " + m.lineNumber() + ")");
            return true;
        }
    }

    private Intent camera() {
        try {
            File dir = new File(getCacheDir(), "camera");
            dir.mkdirs();
            File[] old = dir.listFiles();
            if (old != null) for (File f : old) f.delete();                  // the page keeps its own copy of each photo
            photo = FileProvider.getUriForFile(this, getPackageName() + ".files", File.createTempFile("photo", ".jpg", dir));
            Intent i = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, photo);
            i.setClipData(ClipData.newRawUri("", photo));
            i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            if (i.resolveActivity(getPackageManager()) != null) return i;
        } catch (IOException e) {
            Log.w(TAG, "camera", e);
        }
        photo = null;
        return null;                                                        // no camera app: offer the file chooser
    }

    /** Called by the page (after.js). */
    private class PageInterface {
        @JavascriptInterface
        public void save(String path, String name) {
            File f = new File(path);
            try {                                                           // only files Python made for saving
                if (!f.getCanonicalPath().startsWith(new File(getCacheDir(), "tk_out").getCanonicalPath() + File.separator)) return;
            } catch (IOException e) {
                return;
            }
            runOnUiThread(() -> {
                toSave = f;
                String ext = name.substring(name.lastIndexOf('.') + 1).toLowerCase(java.util.Locale.ROOT);
                String type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
                Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType(type == null ? "application/octet-stream" : type).putExtra(Intent.EXTRA_TITLE, name);
                try { startActivityForResult(i, SAVE); } catch (ActivityNotFoundException e) { toast("This phone has no file manager to save with"); }
            });
        }
    }

    // ------------------------------------------------------------------------------------------------ answers
    @Override
    protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code == PICK && pickDone != null) {
            Uri[] got = null;
            if (result == RESULT_OK) {
                if (photo != null) got = new Uri[]{photo};
                else if (data != null && data.getClipData() != null) {
                    ClipData c = data.getClipData();
                    got = new Uri[c.getItemCount()];
                    for (int k = 0; k < got.length; k++) got[k] = c.getItemAt(k).getUri();
                } else if (data != null && data.getData() != null) got = new Uri[]{data.getData()};
            }
            photo = null;
            pickDone.onReceiveValue(got);
            pickDone = null;
        } else if (code == SAVE && toSave != null) {
            File f = toSave;
            toSave = null;
            Uri to = result == RESULT_OK && data != null ? data.getData() : null;
            if (to != null) new Thread(() -> {
                String said = "Saved";
                try (InputStream in = new FileInputStream(f); OutputStream out = getContentResolver().openOutputStream(to, "wt")) { copy(in, out); }
                catch (Exception e) { Log.e(TAG, "save", e); said = "Could not save: " + e.getMessage(); }
                f.delete();
                toast(said);
            }).start();
        }
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
        if (code != LOCATION || locationDone == null) return;
        boolean ok = false;
        for (int g : grants) ok |= g == PackageManager.PERMISSION_GRANTED;  // "approximate" is accepted too; the page shows the accuracy
        locationDone.invoke(locationFor, ok, false);
        locationDone = null;
    }

    private void toast(String text) { runOnUiThread(() -> Toast.makeText(this, text, Toast.LENGTH_LONG).show()); }

    // ------------------------------------------------------------------------------------------------ the screen's life
    @Override
    protected void onPause() {
        super.onPause();
        PyObject s = server;                         // write the table now: Android may end the app at any time after this
        if (s != null) new Thread(() -> s.callAttr("flush")).start();
    }

    @Override
    public void onBackPressed() {
        if (web == null) { super.onBackPressed(); return; }
        // Back closes an open window of the page first; otherwise the app goes to the background and stays ready
        web.evaluateJavascript("(()=>{for(const[id,b]of[['conf','claterb'],['detail','dclose'],['hw','hwx']]){const e=document.getElementById(id);"
                + "if(e&&!e.hidden){document.getElementById(b).click();return true}}return false})()",
                closed -> { if (!"true".equals(closed)) moveTaskToBack(true); });
    }

    @Override
    protected void onDestroy() {
        if (current == this) current = null;
        if (question != null) question.dismiss();    // answers "cancel", so the Toolkit's thread is not left waiting
        if (web != null) web.destroy();
        super.onDestroy();
    }

    // ------------------------------------------------------------------------------------------------ questions from Python
    /** Used by phone/dialogs.py from the Toolkit's own thread. */
    public static class Bridge {
        public int ask(String title, String text, String options, int cancel) throws InterruptedException, JSONException {
            JSONArray labels = new JSONArray(options);
            for (int n = 0; n < 100 && (current == null || current.isFinishing()); n++) Thread.sleep(100);
            MainActivity a = current;
            if (a == null) return cancel;
            SynchronousQueue<Integer> answer = new SynchronousQueue<>();
            a.runOnUiThread(() -> a.showQuestion(title, text, labels, cancel, answer));
            return answer.take();
        }

        public void notify(String text) {
            MainActivity a = current;
            if (a != null) a.toast(text);
        }
    }

    private void showQuestion(String title, String text, JSONArray labels, int cancel, SynchronousQueue<Integer> answer) {
        if (isFinishing() || isDestroyed()) {
            new Thread(() -> { try { answer.put(cancel); } catch (InterruptedException ignored) { } }).start();
            return;
        }
        float dp = getResources().getDisplayMetrics().density;
        android.widget.LinearLayout box = new android.widget.LinearLayout(this);
        box.setOrientation(android.widget.LinearLayout.VERTICAL);
        box.setPadding((int) (20 * dp), (int) (12 * dp), (int) (20 * dp), (int) (12 * dp));
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(15);
        t.setPadding(0, 0, 0, (int) (12 * dp));
        box.addView(t);
        int[] chosen = {cancel};
        android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        scroll.addView(box);
        AlertDialog d = new AlertDialog.Builder(this).setTitle(title).setView(scroll).create();
        for (int k = 0; k < labels.length(); k++) {
            android.widget.Button b = new android.widget.Button(this);
            b.setText(labels.optString(k));
            b.setAllCaps(false);
            int which = k;
            b.setOnClickListener(v -> { chosen[0] = which; d.dismiss(); });
            box.addView(b);
        }
        d.setCanceledOnTouchOutside(false);
        d.setOnDismissListener(x -> {
            if (question == d) question = null;
            new Thread(() -> { try { answer.put(chosen[0]); } catch (InterruptedException ignored) { } }).start();
        });
        question = d;
        d.show();
    }
}
