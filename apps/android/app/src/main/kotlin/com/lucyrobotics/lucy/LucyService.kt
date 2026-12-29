package com.lucyrobotics.lucy

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import android.os.PowerManager
import android.util.Log
import java.io.File
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.zip.ZipFile

class LucyService : Service() {
    private val worker = ThreadPoolExecutor(1, 1, 0, TimeUnit.SECONDS, LinkedBlockingQueue())
    private lateinit var image: UbuntuImage
    private lateinit var stack: LucyStack
    private lateinit var arm: ArmUsb
    private lateinit var wakeLock: PowerManager.WakeLock
    private var permissionAsked = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        image = UbuntuImage(
            filesDir,
            version = ZipFile(applicationInfo.sourceDir).use { it.getEntry("assets/$IMAGE").crc.toString() },
            packedSize = assets.openFd(IMAGE).use { it.length },
            open = { assets.open(IMAGE) },
        )
        stack = LucyStack(Proot(File(applicationInfo.nativeLibraryDir), image, cacheDir), image)
        arm = ArmUsb(this, image)
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL, getString(R.string.channel), NotificationManager.IMPORTANCE_LOW),
        )
        wakeLock = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "lucy:robot")
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForeground(NOTIFICATION, notification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
        if (intent?.action == ACTION_STOP) {
            worker.execute { stop(LucyStatus.Stopped) }
        } else {
            if (!wakeLock.isHeld) wakeLock.acquire()
            worker.execute(::follow)
        }
        return START_NOT_STICKY
    }

    override fun onTaskRemoved(rootIntent: Intent?) {
        worker.execute { if (stack.backend != Backend.HARDWARE) stop(LucyStatus.Stopped) }
    }

    override fun onDestroy() {
        worker.shutdown()
        if (wakeLock.isHeld) wakeLock.release()
    }

    private fun follow() {
        try {
            image.install { publish(LucyStatus.Installing(it)) }
            val adapter = arm.adapter()
            if (adapter != null && !arm.allowed(adapter) && !permissionAsked) {
                permissionAsked = true
                arm.askPermission(adapter, command(ACTION_START, PendingIntent.FLAG_MUTABLE))
                return
            }
            val allowed = adapter?.takeIf(arm::allowed)
            if (allowed != null && !arm.connected) arm.connect(allowed)
            run(if (allowed != null) Backend.HARDWARE else stack.backend ?: Backend.EMULATOR)
        } catch (e: NotEnoughSpace) {
            stop(LucyStatus.NoSpace(e.neededGb))
        } catch (e: Exception) {
            Log.e(TAG, "Lucy could not start", e)
            stop(LucyStatus.Failed(e.message ?: e.toString()))
        }
    }

    private fun run(backend: Backend) {
        if (status == LucyStatus.Ready(backend) && stack.running) return
        if (!stack.running || stack.backend != backend) {
            stack.stop()
            publish(LucyStatus.Starting(StartStep.LAUNCHING))
            stack.start(backend, ::advance) { ended ->
                worker.execute { stop(LucyStatus.Failed(ended.lastLine)) }
            }
        }
        if (stack.awaitRobot(givenUp = worker.queue::isNotEmpty)) {
            publish(LucyStatus.Ready(backend))
            getSystemService(NotificationManager::class.java).notify(NOTIFICATION, notification())
        }
    }

    private fun stop(status: LucyStatus) {
        stack.stop()
        arm.disconnect()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
        publish(status)
    }

    private fun notification(): Notification {
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        val text = when ((status as? LucyStatus.Ready)?.backend) {
            Backend.HARDWARE -> R.string.running_arm
            Backend.EMULATOR -> R.string.running_emulator
            null -> R.string.starting
        }
        return Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(getString(text))
            .setContentIntent(open)
            .setOngoing(true)
            .setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .addAction(
                Notification.Action.Builder(
                    null, getString(R.string.stop), command(ACTION_STOP, PendingIntent.FLAG_IMMUTABLE),
                ).build(),
            )
            .build()
    }

    private fun command(action: String, mutability: Int): PendingIntent = PendingIntent.getForegroundService(
        this, 0, intent(this, action), mutability or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    companion object {
        private const val TAG = "Lucy"
        private const val IMAGE = "lucy.image"
        private const val CHANNEL = "lucy"
        private const val NOTIFICATION = 1
        private const val ACTION_START = "com.lucyrobotics.lucy.START"
        private const val ACTION_STOP = "com.lucyrobotics.lucy.STOP"

        @Volatile
        var status: LucyStatus = LucyStatus.Starting(StartStep.LAUNCHING)
            private set

        @Volatile
        var onStatus: ((LucyStatus) -> Unit)? = null

        fun start(context: Context) {
            context.startForegroundService(intent(context, ACTION_START))
        }

        private fun intent(context: Context, action: String) =
            Intent(context, LucyService::class.java).setAction(action)

        @Synchronized
        private fun advance(step: StartStep) {
            val current = status
            if (current is LucyStatus.Starting && step > current.step) publish(LucyStatus.Starting(step))
        }

        @Synchronized
        private fun publish(changed: LucyStatus) {
            if (status == changed) return
            status = changed
            onStatus?.invoke(changed)
        }
    }
}
