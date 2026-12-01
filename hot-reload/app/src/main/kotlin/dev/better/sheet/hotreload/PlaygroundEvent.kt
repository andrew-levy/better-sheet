package dev.better.sheet.hotreload

internal enum class EventMode {
    DRAFT,
    PREVIEW;

    fun label(): String = name.lowercase().replaceFirstChar { it.titlecase() }
}

internal sealed interface PlaygroundEvent {
    data class Submit(val mode: EventMode) : PlaygroundEvent {
        fun label(): String = "Sent ${mode.label()}"
    }
}
