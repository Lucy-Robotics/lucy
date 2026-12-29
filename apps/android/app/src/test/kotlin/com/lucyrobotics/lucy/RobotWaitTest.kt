package com.lucyrobotics.lucy

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class RobotWaitTest {
    private val wait = RobotWait(jointsMs = 30_000)

    @Test
    fun `the panel opens as soon as the robot has joints`() {
        assertFalse(wait.over("[]", 1_000))
        assertTrue(wait.over("""["Rotation","Pitch"]""", 2_000))
    }

    @Test
    fun `the panel opens for an arm that waits for its calibration`() {
        assertFalse(wait.over("[]", 1_000))
        assertFalse(wait.over("[]", 30_999))
        assertTrue(wait.over("[]", 31_000))
    }

    @Test
    fun `the wait only counts once Lucy answers`() {
        assertFalse(wait.over(null, 100_000))
        assertFalse(wait.over("[]", 200_000))
    }
}
