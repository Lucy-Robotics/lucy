package com.lucyrobotics.lucy

class RobotWait(private val jointsMs: Long) {
    private var answeredAt: Long? = null

    // An arm without calibration never publishes joints, and the panel is where it gets one.
    fun over(joints: String?, nowMs: Long): Boolean {
        if (joints == null) return false
        val since = answeredAt ?: nowMs.also { answeredAt = it }
        return '"' in joints || nowMs - since >= jointsMs
    }
}
