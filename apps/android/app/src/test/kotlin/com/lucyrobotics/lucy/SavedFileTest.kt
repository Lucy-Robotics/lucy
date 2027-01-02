package com.lucyrobotics.lucy

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SavedFileTest {
    @Test
    fun `the file of the panel keeps its name, its type and its text`() {
        val file = SavedFile.from("data:application/json;name=a%20b.json;charset=utf-8,%7B%22%C3%A9%22%3A%20%22+1%2C%202%22%7D")!!

        assertEquals("a b.json", file.name)
        assertEquals("application/json", file.type)
        assertEquals("{\"é\": \"+1, 2\"}", file.text)
    }

    @Test
    fun `any other download is left out`() {
        assertNull(SavedFile.from("https://example.com/a,b"))
        assertNull(SavedFile.from("data:text/plain,no name"))
    }
}
