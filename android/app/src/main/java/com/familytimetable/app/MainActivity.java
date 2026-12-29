package com.familytimetable.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Log;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.JavascriptInterface;
import android.webkit.JsPromptResult;
import android.webkit.JsResult;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

/**
 * 가족 시간표 — 저장소의 웹앱(index.html·manifest.json·sw.js)을
 * assets/www 에 그대로 담아 오프라인에서도 열리고,
 * 선택형 클라우드 동기화(구글 Apps Script 웹 앱)와는 인터넷이 될 때 동기화되는 WebView 앱.
 */
public class MainActivity extends Activity {

    private static final String TAG = "FamilyTimetable";
    private static final String START_URL = "file:///android_asset/www/index.html";
    private static final int BG_COLOR = 0xFFF4F6FB;
    private static final int REQ_FILE_CHOOSER = 4001;

    private WebView webView;
    private ValueCallback<Uri[]> filePathCallback;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(BG_COLOR);
        root.setLayoutParams(new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        webView = new WebView(this);
        webView.setLayoutParams(new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT));
        webView.setBackgroundColor(BG_COLOR);
        configureWebView(webView);
        root.addView(webView);

        setContentView(root);
        webView.loadUrl(START_URL);
    }

    private void configureWebView(WebView view) {
        WebSettings s = view.getSettings();

        s.setJavaScriptEnabled(true);
        // 설정·일정·학원비를 localStorage 에 보관한다.
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);

        // assets/www 를 file:// 로 열고, 그 안에서 https://script.google.com 으로 직접 통신한다.
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setAllowFileAccessFromFileURLs(true);
        s.setAllowUniversalAccessFromFileURLs(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

        // 모바일 웹앱 뷰포트를 그대로 쓰고, 확대·축소는 막아 앱처럼 보이게 한다.
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setTextZoom(100);
        s.setSupportMultipleWindows(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setGeolocationEnabled(false);
        s.setSaveFormData(false);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            s.setSafeBrowsingEnabled(false);
        }
        // index.html 이 라이트 모드로 고정되어 있으므로 시스템 다크모드 강제 반전을 끈다.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            s.setForceDark(WebSettings.FORCE_DARK_OFF);
        }

        view.setVerticalScrollBarEnabled(false);
        view.setHorizontalScrollBarEnabled(false);

        // 시간표 과목을 길게 눌러 드래그할 때 WebView 기본 롱클릭(텍스트 선택·메뉴)이 뜨지 않게 한다.
        // 페이지 쪽 롱프레스 타이머와 포인터 이벤트는 그대로 동작한다.
        view.setOnLongClickListener(new View.OnLongClickListener() {
            @Override
            public boolean onLongClick(View v) {
                return true;
            }
        });

        // 파일로 내보내기·클립보드 복사를 더 안정적으로 처리하는 다리
        view.addJavascriptInterface(new AndroidBridge(), "AndroidBridge");

        view.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest request) {
                return handleUrl(request.getUrl());
            }

            @Override
            @SuppressWarnings("deprecation")
            public boolean shouldOverrideUrlLoading(WebView v, String url) {
                return handleUrl(Uri.parse(url));
            }
        });

        // alert() · confirm() · prompt() 를 안드로이드 다이얼로그로 띄우고,
        // JSON 파일 불러오기(file input)를 파일 선택 창으로 연결한다.
        view.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onJsAlert(WebView v, String url, String message, final JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton("확인", new DialogInterface.OnClickListener() {
                            @Override
                            public void onClick(DialogInterface dialog, int which) {
                                result.confirm();
                            }
                        })
                        .setCancelable(false)
                        .show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView v, String url, String message, final JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton("확인", new DialogInterface.OnClickListener() {
                            @Override
                            public void onClick(DialogInterface dialog, int which) {
                                result.confirm();
                            }
                        })
                        .setNegativeButton("취소", new DialogInterface.OnClickListener() {
                            @Override
                            public void onClick(DialogInterface dialog, int which) {
                                result.cancel();
                            }
                        })
                        .setCancelable(false)
                        .show();
                return true;
            }

            @Override
            public boolean onJsPrompt(WebView v, String url, String message, String defaultValue,
                                      final JsPromptResult result) {
                final EditText input = new EditText(MainActivity.this);
                input.setText(defaultValue == null ? "" : defaultValue);
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setView(input)
                        .setPositiveButton("확인", new DialogInterface.OnClickListener() {
                            @Override
                            public void onClick(DialogInterface dialog, int which) {
                                result.confirm(input.getText().toString());
                            }
                        })
                        .setNegativeButton("취소", new DialogInterface.OnClickListener() {
                            @Override
                            public void onClick(DialogInterface dialog, int which) {
                                result.cancel();
                            }
                        })
                        .setCancelable(false)
                        .show();
                return true;
            }

            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = callback;
                Intent intent;
                try {
                    intent = params.createIntent();
                } catch (Exception e) {
                    intent = new Intent(Intent.ACTION_GET_CONTENT);
                }
                // JSON 파일은 기기에 따라 MIME 형식이 제각각이라 아무 파일이나 고를 수 있게 한다.
                intent.setType("*/*");
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                try {
                    startActivityForResult(Intent.createChooser(intent, "JSON 파일 선택"), REQ_FILE_CHOOSER);
                } catch (ActivityNotFoundException e) {
                    filePathCallback = null;
                    return false;
                }
                return true;
            }

            @Override
            public void onConsoleMessage(String message, int lineNumber, String sourceID) {
                Log.d(TAG, sourceID + ":" + lineNumber + " " + message);
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQ_FILE_CHOOSER) {
            if (filePathCallback == null) return;
            Uri[] result = null;
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                result = new Uri[]{ data.getData() };
            }
            filePathCallback.onReceiveValue(result);
            filePathCallback = null;
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    /** 앱 안의 페이지는 WebView 에서, 바깥 링크는 기본 브라우저에서 연다. */
    private boolean handleUrl(Uri uri) {
        if (uri == null) {
            return true;
        }
        String scheme = uri.getScheme();
        if (scheme == null || "file".equals(scheme) || "about".equals(scheme)
                || "javascript".equals(scheme)) {
            return false;
        }
        if ("http".equals(scheme) || "https".equals(scheme)
                || "mailto".equals(scheme) || "tel".equals(scheme)) {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, uri));
            } catch (ActivityNotFoundException e) {
                Log.w(TAG, "열 수 있는 앱이 없습니다: " + uri);
            }
            return true;
        }
        return true;
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            handleBack();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    /**
     * 열려 있는 모달이 있으면 닫고, 웹 히스토리가 있으면 뒤로, 아니면 앱을 끝낸다.
     */
    private void handleBack() {
        if (webView == null) {
            finish();
            return;
        }
        final String js = "(function(){"
                + "var m=document.querySelector('.modal-backdrop.open');"
                + "if(!m){return 'none';}"
                + "var btns=Array.prototype.slice.call(m.querySelectorAll('[onclick]'));"
                + "for(var i=0;i<btns.length;i++){"
                + "  var a=btns[i].getAttribute('onclick')||'';"
                + "  if(/close/i.test(a)){btns[i].click();return 'closed';}"
                + "}"
                + "m.classList.remove('open');return 'closed';"
                + "})()";
        webView.evaluateJavascript(js, value -> {
            boolean closed = value != null && value.contains("closed");
            if (closed) {
                return;
            }
            if (webView.canGoBack()) {
                webView.goBack();
            } else {
                finish();
            }
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (webView != null) {
            webView.onResume();
        }
    }

    @Override
    protected void onPause() {
        if (webView != null) {
            webView.onPause();
        }
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (filePathCallback != null) {
            filePathCallback.onReceiveValue(null);
            filePathCallback = null;
        }
        if (webView != null) {
            webView.setWebChromeClient(null);
            webView.setWebViewClient(null);
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }

    /** 웹 페이지에서 부르는 안드로이드 기능 (파일 저장 · 클립보드 복사) */
    public class AndroidBridge {
        /** 텍스트 파일을 기기 다운로드 폴더에 저장한다. 저장 경로(표시용)를 돌려준다. */
        @JavascriptInterface
        public String saveTextFile(String filename, String content) {
            String safeName = (filename == null || filename.trim().isEmpty())
                    ? "family-timetable.json" : filename.replaceAll("[\\\\/:*?\"<>|]", "_");
            try {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    ContentValues values = new ContentValues();
                    values.put(MediaStore.Downloads.DISPLAY_NAME, safeName);
                    values.put(MediaStore.Downloads.MIME_TYPE, "application/json");
                    values.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/FamilyTimetable");
                    ContentResolver resolver = getContentResolver();
                    Uri uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                    if (uri == null) return "";
                    try (OutputStream os = resolver.openOutputStream(uri)) {
                        if (os != null) os.write((content == null ? "" : content).getBytes(StandardCharsets.UTF_8));
                    }
                    return "다운로드/FamilyTimetable/" + safeName;
                } else {
                    File dir = getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
                    if (dir == null) dir = getFilesDir();
                    if (!dir.exists()) dir.mkdirs();
                    File out = new File(dir, safeName);
                    try (FileOutputStream fos = new FileOutputStream(out)) {
                        fos.write((content == null ? "" : content).getBytes(StandardCharsets.UTF_8));
                    }
                    return out.getAbsolutePath();
                }
            } catch (Exception e) {
                Log.e(TAG, "saveTextFile 실패", e);
                return "";
            }
        }

        /** 문자열을 클립보드에 복사한다. */
        @JavascriptInterface
        public void copyToClipboard(String text) {
            try {
                ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null) {
                    cm.setPrimaryClip(ClipData.newPlainText("가족 시간표", text == null ? "" : text));
                }
            } catch (Exception e) {
                Log.e(TAG, "copyToClipboard 실패", e);
            }
        }
    }
}
