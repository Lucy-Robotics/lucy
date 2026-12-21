package com.lucyrobotics.lucy

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.os.Bundle
import android.util.Log
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView

class MainActivity : Activity() {
    private lateinit var panel: WebView
    private lateinit var message: TextView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        panel = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            setRendererPriorityPolicy(WebView.RENDERER_PRIORITY_IMPORTANT, false)
            webViewClient = PanelClient()
        }
        message = TextView(this).apply {
            gravity = Gravity.CENTER
            textSize = MESSAGE_SP
            setPadding(MESSAGE_PADDING, 0, MESSAGE_PADDING, 0)
            setOnClickListener { if (LucyService.status.ended) LucyService.start(this@MainActivity) }
        }
        setContentView(
            FrameLayout(this).apply {
                addView(panel)
                addView(message)
                setOnApplyWindowInsetsListener { view, insets ->
                    val bars = insets.getInsets(
                        WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime(),
                    )
                    view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
                    WindowInsets.CONSUMED
                }
            },
        )
        requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 0)
        LucyService.onStatus = { runOnUiThread { show(it) } }
        show(LucyService.status)
        LucyService.start(this)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        LucyService.start(this)
    }

    override fun onDestroy() {
        LucyService.onStatus = null
        panel.destroy()
        super.onDestroy()
    }

    private fun show(status: LucyStatus) {
        val ready = status is LucyStatus.Ready
        panel.visibility = if (ready) View.VISIBLE else View.INVISIBLE
        message.visibility = if (ready) View.GONE else View.VISIBLE
        if (ready) panel.loadUrl(LucyStack.PANEL_URL) else message.text = describe(status)
    }

    private fun describe(status: LucyStatus): String = when (status) {
        is LucyStatus.Installing -> getString(R.string.installing, status.percent)
        is LucyStatus.Failed -> getString(R.string.failed, status.reason)
        is LucyStatus.NoSpace -> getString(R.string.no_space, status.neededGb)
        LucyStatus.Stopped -> getString(R.string.stopped)
        LucyStatus.Starting, is LucyStatus.Ready -> getString(R.string.starting)
    }

    private val LucyStatus.ended
        get() = this is LucyStatus.Stopped || this is LucyStatus.Failed || this is LucyStatus.NoSpace

    private inner class PanelClient : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (request.url.toString().startsWith(LucyStack.PANEL_URL)) return false
            try {
                startActivity(Intent(Intent.ACTION_VIEW, request.url))
            } catch (_: ActivityNotFoundException) {
                Log.w("Lucy", "no app opens ${request.url}")
            }
            return true
        }

        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            recreate()
            return true
        }
    }

    private companion object {
        const val MESSAGE_SP = 18f
        const val MESSAGE_PADDING = 64
    }
}
