package com.lucyrobotics.lucy

import android.app.PendingIntent
import android.content.Context
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbManager
import android.system.Os
import android.system.OsConstants
import android.util.Log
import java.io.File
import java.io.IOException
import kotlin.concurrent.thread

class ArmUsb(context: Context, private val image: UbuntuImage) {
    private val usb = context.getSystemService(UsbManager::class.java)
    private val bridge = File(context.applicationInfo.nativeLibraryDir, "libusb_serial_bridge.so")

    @Volatile
    private var bridgePid: Int? = null

    val connected get() = bridgePid != null

    fun adapter(): UsbDevice? =
        usb.deviceList.values.firstOrNull { it.vendorId == ADAPTER_VENDOR && it.productId == ADAPTER_PRODUCT }

    fun allowed(adapter: UsbDevice): Boolean = usb.hasPermission(adapter)

    fun askPermission(adapter: UsbDevice, reply: PendingIntent) = usb.requestPermission(adapter, reply)

    fun connect(adapter: UsbDevice) {
        val connection = usb.openDevice(adapter) ?: throw IOException("the arm's USB adapter does not open")
        val port = File(image.root, "tmp/lucy_serial")
        val pid = try {
            ProgramLauncher.launch(
                arrayOf(bridge.path, port.path, BAUD_RATE, connection.fileDescriptor.toString()),
                connection.fileDescriptor,
            )
        } catch (e: IOException) {
            connection.close()
            throw e
        }
        bridgePid = pid
        thread(name = "arm-usb") {
            ProgramLauncher.awaitExit(pid)
            connection.close()
            if (bridgePid == pid) bridgePid = null
            Log.i(TAG, "the arm's USB bridge ended")
        }
    }

    fun disconnect() {
        bridgePid?.let { runCatching { Os.kill(it, OsConstants.SIGKILL) } }
        bridgePid = null
        File(image.root, "tmp/lucy_serial").delete()
    }

    private companion object {
        const val TAG = "Lucy"
        const val ADAPTER_VENDOR = 0x1a86
        const val ADAPTER_PRODUCT = 0x55d3
        const val BAUD_RATE = "1000000"
    }
}
