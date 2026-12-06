package org.krinea.offline

import android.annotation.SuppressLint
import android.app.Activity
import android.graphics.Color
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/**
 * Krinea offline: the project's Python engine (krinea_core + review_db) runs inside the
 * app on 127.0.0.1 and the interface is loaded from it. No network access is used.
 */
class MainActivity : Activity() {

    private lateinit var webView: WebView
    private lateinit var status: TextView
    private var engineStarted = false

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = FrameLayout(this)

        webView = WebView(this)
        webView.setBackgroundColor(Color.WHITE)
        webView.settings.javaScriptEnabled = true
        webView.settings.domStorageEnabled = true
        webView.webViewClient = WebViewClient()
        root.addView(
            webView,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        )

        status = TextView(this)
        status.text = "Starting the Krinea engine on this phone…"
        status.setTextColor(Color.DKGRAY)
        status.setPadding(64, 64, 64, 64)
        root.addView(
            status,
            FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )

        setContentView(root)

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState)
        }
        startEngine()
    }

    private fun startEngine() {
        if (engineStarted) return
        engineStarted = true

        Thread {
            try {
                if (!Python.isStarted()) {
                    Python.start(AndroidPlatform(applicationContext))
                }
                val dataDir = File(filesDir, "krinea_data")
                dataDir.mkdirs()
                Python.getInstance()
                    .getModule("server")
                    .callAttr("start_server", dataDir.absolutePath, PORT)
            } catch (e: Exception) {
                engineStarted = false
                showMessage("The Krinea engine could not start: " + (e.message ?: e.toString()))
            }
        }.apply {
            isDaemon = true
            name = "KrineaPythonEngine"
        }.start()

        Thread {
            var ready = false
            var attempts = 0
            while (attempts < 240 && !ready) {
                ready = isHealthy()
                if (!ready) {
                    attempts++
                    try {
                        Thread.sleep(500)
                    } catch (interrupted: InterruptedException) {
                        break
                    }
                }
            }
            val loaded = ready
            runOnUiThread {
                if (loaded) {
                    status.visibility = View.GONE
                    webView.loadUrl("http://127.0.0.1:" + PORT + "/")
                } else {
                    showMessage("The Krinea engine did not answer. Close the app and open it again.")
                }
            }
        }.apply {
            isDaemon = true
            name = "KrineaHealthCheck"
        }.start()
    }

    private fun isHealthy(): Boolean {
        return try {
            val connection = URL("http://127.0.0.1:" + PORT + "/health").openConnection() as HttpURLConnection
            connection.connectTimeout = 1000
            connection.readTimeout = 1000
            val code = connection.responseCode
            connection.disconnect()
            code == 200
        } catch (e: Exception) {
            false
        }
    }

    private fun showMessage(text: String) {
        runOnUiThread {
            status.visibility = View.VISIBLE
            status.text = text
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        webView.saveState(outState)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (webView.canGoBack()) {
            webView.goBack()
        } else {
            @Suppress("DEPRECATION")
            super.onBackPressed()
        }
    }

    companion object {
        private const val PORT = 8765
    }
}
