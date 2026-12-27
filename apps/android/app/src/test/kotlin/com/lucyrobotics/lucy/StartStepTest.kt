package com.lucyrobotics.lucy

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.io.File

class StartStepTest {
    @Test
    fun `the start script moves the progress forward`() {
        val shown = File("../image/start").readLines().mapNotNull(StartStep::shownBy)

        assertEquals(StartStep.entries.drop(1), shown)
        assertNull(StartStep.shownBy("panel did not start"))
    }

    @Test
    fun `the bar grows at each step and is only full once Lucy is ready`() {
        val percents = StartStep.entries.map { it.percent }

        assertEquals(percents.sorted().distinct(), percents)
        assertEquals(75, percents.last())
    }
}
