package com.secondscreen.client

import android.app.Activity
import android.content.pm.ActivityInfo
import android.graphics.*
import android.os.Bundle
import android.view.*
import android.widget.*
import java.io.DataInputStream
import java.net.InetSocketAddress
import java.net.Socket
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private var socket: Socket? = null
    private val sender = Executors.newSingleThreadExecutor()
    private lateinit var form: LinearLayout
    private lateinit var screenView: ScreenView
    private var connected = false

    inner class ScreenView : View(this@MainActivity) {
        @Volatile var bmp: Bitmap? = null
        private val dst = RectF()
        private val paint = Paint(Paint.FILTER_BITMAP_FLAG)

        override fun onDraw(c: Canvas) {
            c.drawColor(Color.BLACK)
            val b = bmp ?: return
            val s = minOf(width.toFloat() / b.width, height.toFloat() / b.height)
            val w = b.width * s; val h = b.height * s
            dst.set((width - w) / 2, (height - h) / 2, (width + w) / 2, (height + h) / 2)
            c.drawBitmap(b, null, dst, paint)
        }

        override fun onTouchEvent(e: MotionEvent): Boolean {
            if (dst.width() <= 0f) return true
            val k = when (e.action) {
                MotionEvent.ACTION_DOWN -> "D"
                MotionEvent.ACTION_MOVE -> "M"
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> "U"
                else -> return true
            }
            val x = ((e.x - dst.left) / dst.width()).coerceIn(0f, 1f)
            val y = ((e.y - dst.top) / dst.height()).coerceIn(0f, 1f)
            send("$k $x $y\n")
            return true
        }
    }

    private fun send(msg: String) {
        sender.execute {
            try { socket?.getOutputStream()?.apply { write(msg.toByteArray()); flush() } } catch (_: Exception) {}
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        screenView = ScreenView()
        val prefs = getSharedPreferences("prefs", MODE_PRIVATE)
        form = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 96, 48, 48)
        }
        val title = TextView(this).apply { text = "Phone Second Screen"; textSize = 24f }
        val ip = EditText(this).apply {
            hint = "PC IP (e.g. 192.168.1.5)"; setSingleLine()
            setText(prefs.getString("ip", ""))
        }
        val port = EditText(this).apply {
            hint = "Port"; setSingleLine()
            setText(prefs.getString("port", "5555"))
            inputType = android.text.InputType.TYPE_CLASS_NUMBER
        }
        val btn = Button(this).apply { text = "Connect (Wi-Fi)" }
        val usb = Button(this).apply { text = "Connect via USB" }
        val info = TextView(this).apply {
            text = "USB: enable USB debugging, plug into PC, start the PC program in USB mode, then tap Connect via USB."
            textSize = 13f
        }
        form.addView(title); form.addView(ip); form.addView(port)
        form.addView(btn); form.addView(usb); form.addView(info)
        setContentView(form)

        fun go(host: String, p: Int, label: String) {
            btn.isEnabled = false; usb.isEnabled = false
            (if (host == "127.0.0.1") usb else btn).text = "Connecting..."
            Thread { connect(host, p, listOf(btn to "Connect (Wi-Fi)", usb to "Connect via USB")) }.start()
        }

        btn.setOnClickListener {
            val host = ip.text.toString().trim()
            val p = port.text.toString().trim().toIntOrNull()
            if (host.isEmpty() || p == null) {
                Toast.makeText(this, "Enter IP and port", Toast.LENGTH_SHORT).show(); return@setOnClickListener
            }
            prefs.edit().putString("ip", host).putString("port", p.toString()).apply()
            go(host, p, "wifi")
        }
        usb.setOnClickListener {
            val p = port.text.toString().trim().toIntOrNull() ?: 5555
            go("127.0.0.1", p, "usb")
        }
    }

    private fun connect(host: String, port: Int, buttons: List<Pair<Button, String>>) {
        var err: String? = null
        try {
            val s = Socket()
            s.connect(InetSocketAddress(host, port), 5000)
            s.tcpNoDelay = true
            socket = s
            connected = true
            runOnUiThread { showScreen() }
            val dm = resources.displayMetrics
            val w = maxOf(dm.widthPixels, dm.heightPixels)
            val h = minOf(dm.widthPixels, dm.heightPixels)
            send("HELLO $w $h\n")
            val inp = DataInputStream(s.getInputStream().buffered())
            while (connected) {
                val len = inp.readInt()
                val buf = ByteArray(len)
                inp.readFully(buf)
                BitmapFactory.decodeByteArray(buf, 0, len)?.let {
                    screenView.bmp = it
                    screenView.postInvalidate()
                }
            }
        } catch (e: Exception) {
            err = e.message ?: "Connection failed"
        }
        runOnUiThread {
            disconnect()
            buttons.forEach { (b, label) -> b.isEnabled = true; b.text = label }
            if (err != null) Toast.makeText(this, "Disconnected: $err", Toast.LENGTH_LONG).show()
        }
    }

    private fun showScreen() {
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_FULLSCREEN or
            View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or
            View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
        setContentView(screenView)
    }

    private fun disconnect() {
        connected = false
        try { socket?.close() } catch (_: Exception) {}
        socket = null
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_VISIBLE
        if (form.parent != null) (form.parent as ViewGroup).removeView(form)
        setContentView(form)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (connected) disconnect() else super.onBackPressed()
    }
}
