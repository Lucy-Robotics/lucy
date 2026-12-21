package com.lucyrobotics.lucy

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LucyStackTest {
    @Test
    fun `the panel waits until the robot has joints`() {
        assertFalse(LucyStack.namesJoints("[]"))
        assertTrue(LucyStack.namesJoints("""["Rotation","Pitch"]"""))
    }
}
