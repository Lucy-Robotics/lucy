package com.lucyrobotics.lucy

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class StartStepTest {
    @Test
    fun `Lucy's own log lines move the progress forward`() {
        val log = listOf(
            "[INFO] [launch.user]: lucy.launch: robot_package=so_arm101_urdf backend=hardware bridge=host ROS_DOMAIN_ID=0",
            "[calibration_node-5] [INFO] [1797.48] [lucy_calibration]: Calibration ready (real hardware)",
            "[wait_for_config_get-1] [INFO] [1797.50] [lucy_wait_for_service]: /config/get is up",
            "[lucy-api-7] Control Panel: http://localhost:4004",
        )

        assertEquals(StartStep.entries.drop(1), log.map(StartStep::shownBy))
        assertNull(StartStep.shownBy("[python-6] tick took longer than expected 2.85ms"))
    }

    @Test
    fun `the bar grows at each step and is only full once Lucy is ready`() {
        val percents = StartStep.entries.map { it.percent }

        assertEquals(percents.sorted().distinct(), percents)
        assertEquals(83, percents.last())
    }
}
