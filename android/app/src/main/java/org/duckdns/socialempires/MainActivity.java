package org.duckdns.socialempires;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

/** Muestra el juego a pantalla completa. Las partidas están en el servidor: aquí solo se guarda la sesión. */
public class MainActivity extends Activity {
    private static final String TAG = "SocialEmpires";
    private static final String OFFLINE = "file:///android_asset/sin-conexion.html";
    private FrameLayout frame;
    private WebView web;
    private long lastBack;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        frame = new FrameLayout(this);
        frame.setBackgroundColor(getColor(R.color.sky));
        frame.setOnApplyWindowInsetsListener((view, insets) -> {
            // Sin taparse con la cámara ni con el teclado.
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                Insets free = insets.getInsets(WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(free.left, free.top, free.right, free.bottom);
                return WindowInsets.CONSUMED;
            }
            return view.onApplyWindowInsets(insets);
        });
        setContentView(frame);
        web = createWeb();
        frame.addView(web);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0, this::goBack);
        }
        if (saved == null || web.restoreState(saved) == null) web.loadUrl(BuildConfig.GAME);
    }

    private WebView createWeb() {
        WebView view = new WebView(this);
        view.setBackgroundColor(getColor(R.color.sky));
        view.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings settings = view.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setTextZoom(100); // La letra grande del sistema descolocaría la barra del juego.
        settings.setUserAgentString(settings.getUserAgentString() + " SocialEmpiresApp/" + BuildConfig.VERSION_NAME);
        view.setWebViewClient(new Client());
        return view;
    }

    private final class Client extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri link = request.getUrl();
            if ("https".equals(link.getScheme()) && Uri.parse(BuildConfig.GAME).getHost().equals(link.getHost())) return false;
            // Lo que no es el juego se abre en el navegador.
            if (request.isForMainFrame() && request.hasGesture() && ("https".equals(link.getScheme()) || "mailto".equals(link.getScheme()))) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, link));
                } catch (ActivityNotFoundException missing) {
                    Log.w(TAG, "Nada puede abrir el enlace");
                }
            }
            return true;
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            Log.i(TAG, "Pagina lista: " + view.getTitle());
            CookieManager.getInstance().flush();
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            if (!request.isForMainFrame()) return;
            Log.w(TAG, "Sin conexion: " + error.getDescription());
            view.loadUrl(OFFLINE);
        }

        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            // Sin memoria, Android cierra la página: se vuelve a abrir en lugar de cerrar el juego.
            Log.w(TAG, "La pagina se cerro; se abre otra vez");
            frame.removeView(view);
            view.destroy();
            web = createWeb();
            frame.addView(web);
            web.loadUrl(BuildConfig.GAME);
            return true;
        }
    }

    /** «Atrás» cierra la ventana abierta del juego; si no queda ninguna, sale a la segunda. */
    private void goBack() {
        web.evaluateJavascript("Boolean(window.socialEmpires && window.socialEmpires.back && window.socialEmpires.back())", handled -> {
            if ("true".equals(handled)) return;
            long now = System.currentTimeMillis();
            if (now - lastBack < 2500) { finish(); return; }
            lastBack = now;
            Toast.makeText(this, R.string.exit_hint, Toast.LENGTH_SHORT).show();
        });
    }

    @Override
    @SuppressWarnings("deprecation") // Android 12 y anteriores.
    public void onBackPressed() { goBack(); }

    @Override
    @SuppressWarnings("deprecation") // Android 10 y anteriores.
    public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (!focused) return;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            WindowInsetsController bars = getWindow().getInsetsController();
            if (bars == null) return;
            bars.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            bars.hide(WindowInsets.Type.systemBars());
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    protected void onPause() {
        CookieManager.getInstance().flush();
        web.onPause();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onDestroy() {
        frame.removeAllViews();
        web.destroy();
        super.onDestroy();
    }
}
