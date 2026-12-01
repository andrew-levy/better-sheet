package dev.better.sheet.hotreload

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable

@Composable
internal fun PatchableHeading() {
    Text("Hot reload sheet", style = MaterialTheme.typography.titleLarge)
}
