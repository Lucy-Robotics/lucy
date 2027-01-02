package com.lucyrobotics.lucy

import java.net.URLDecoder

class SavedFile(val name: String, val type: String, val text: String) {
    companion object {
        fun from(url: String): SavedFile? {
            val comma = url.indexOf(',')
            if (!url.startsWith("data:") || comma < 0) return null
            val header = url.substring("data:".length, comma).split(';')
            val name = header.firstOrNull { it.startsWith("name=") }?.removePrefix("name=") ?: return null
            return SavedFile(decode(name), header.first(), decode(url.substring(comma + 1)))
        }

        private fun decode(text: String) = URLDecoder.decode(text.replace("+", "%2B"), "UTF-8")
    }
}
