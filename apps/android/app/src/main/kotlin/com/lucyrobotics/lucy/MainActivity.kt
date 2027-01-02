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
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {
    private lateinit var panel: WebView
    private lateinit var waiting: LinearLayout
    private lateinit var message: TextView
    private lateinit var progress: ProgressBar
    private var toSave: SavedFile? = null
    private val statusListener: (LucyStatus) -> Unit = { runOnUiThread { show(it) } }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        panel = WebView(this).apply {
            setBackgroundColor(getColor(R.color.background))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.userAgentString += " LucyAndroid"
            setRendererPriorityPolicy(WebView.RENDERER_PRIORITY_IMPORTANT, false)
            webViewClient = PanelClient()
            setDownloadListener { url, _, _, _, _ -> SavedFile.from(url)?.let(::chooseWhereToSave) }
        }
        message = TextView(this).apply {
            gravity = Gravity.CENTER
            textSize = MESSAGE_SP
        }
        progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal)
        waiting = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(WAITING_PADDING, 0, WAITING_PADDING, 0)
            addView(message)
            addView(
                progress,
                LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
                    .apply { topMargin = PROGRESS_MARGIN },
            )
            setOnClickListener { if (LucyService.status.ended) LucyService.start(this@MainActivity) }
        }
        setContentView(
            FrameLayout(this).apply {
                addView(panel)
                addView(waiting)
                setOnApplyWindowInsetsListener { view, insets ->
                    val bars = insets.getInsets(
                        WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime(),
                    )
                    view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
                    WindowInsets.CONSUMED
                }
            },
        )
        LucyService.onStatus = statusListener
        show(LucyService.status)
    }

    override fun onStart() {
        super.onStart()
        LucyService.start(this)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        LucyService.start(this)
    }

    override fun onDestroy() {
        if (LucyService.onStatus === statusListener) LucyService.onStatus = null
        panel.destroy()
        super.onDestroy()
    }

    private fun chooseWhereToSave(file: SavedFile) {
        toSave = file
        val saveAs = Intent(Intent.ACTION_CREATE_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE)
            .setType(file.type)
            .putExtra(Intent.EXTRA_TITLE, file.name)
        try {
            startActivityForResult(saveAs, SAVE_FILE)
        } catch (_: ActivityNotFoundException) {
            Log.w("Lucy", "no app saves ${file.name}")
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        val place = data?.data
        val file = toSave
        toSave = null
        if (requestCode != SAVE_FILE || resultCode != RESULT_OK || place == null) return
        val saved = runCatching {
            val text = checkNotNull(file).text.toByteArray()
            checkNotNull(contentResolver.openOutputStream(place, "wt")).use { it.write(text) }
        }
        if (saved.isFailure) Toast.makeText(this, R.string.not_saved, Toast.LENGTH_LONG).show()
    }

    private fun show(status: LucyStatus) {
        val ready = status is LucyStatus.Ready
        panel.visibility = if (ready) View.VISIBLE else View.INVISIBLE
        waiting.visibility = if (ready) View.GONE else View.VISIBLE
        val percent = percent(status)
        progress.visibility = if (percent == null) View.INVISIBLE else View.VISIBLE
        progress.isIndeterminate = percent == 0
        progress.setProgress(percent ?: 0, true)
        if (ready) panel.loadUrl(LucyStack.PANEL_URL) else message.text = describe(status)
        if (status == LucyStatus.Ready(Backend.HARDWARE)) requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 0)
    }

    private fun percent(status: LucyStatus): Int? = when (status) {
        is LucyStatus.Installing -> status.percent
        is LucyStatus.Starting -> status.step.percent
        else -> null
    }

    private fun describe(status: LucyStatus): String = when (status) {
        is LucyStatus.Installing -> getString(R.string.installing, status.percent)
        is LucyStatus.Failed -> getString(R.string.failed, status.reason)
        is LucyStatus.NoSpace -> getString(R.string.no_space, status.neededGb)
        LucyStatus.Stopped -> getString(R.string.stopped)
        is LucyStatus.Starting -> getString(status.step.label)
        is LucyStatus.Ready -> getString(R.string.starting)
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
        const val SAVE_FILE = 1
        const val WAITING_PADDING = 96
        const val PROGRESS_MARGIN = 48
    }
}
