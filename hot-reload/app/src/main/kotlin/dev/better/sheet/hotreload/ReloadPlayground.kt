package dev.better.sheet.hotreload

import android.content.Context
import android.os.Process
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.ViewCompositionStrategy
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import dev.better.sheet.BetterSheetHost
import dev.better.sheet.SheetBehavior
import dev.better.sheet.SheetBodyMode
import dev.better.sheet.SheetSnapPoint
import dev.better.sheet.rememberSheetState
import java.util.UUID
import kotlinx.coroutines.launch

internal fun createPlaygroundView(
    context: Context,
    model: PlaygroundModel,
    activityId: Int,
    fragmentId: Int,
    dispatchEvent: () -> Unit,
): ComposeView = ComposeView(context).apply {
    setViewCompositionStrategy(ViewCompositionStrategy.DisposeOnViewTreeLifecycleDestroyed)
    setContent { ReloadPlayground(model, activityId, fragmentId, dispatchEvent) }
}

@Composable
private fun ReloadPlayground(
    model: PlaygroundModel,
    activityId: Int,
    fragmentId: Int,
    dispatchEvent: () -> Unit,
) {
    val sheet = rememberSheetState(initialSnapPoint = "peek")
    val list = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val density = LocalDensity.current
    val compositionId = remember { UUID.randomUUID().toString().take(8) }
    var height by remember { mutableIntStateOf(0) }
    val snapPoints = remember(model.measurements) {
        listOf(SheetSnapPoint.fixed("peek", 330.dp), SheetSnapPoint.expanded())
    }

    MaterialTheme {
        Surface(Modifier.fillMaxSize()) {
            Box(Modifier.fillMaxSize()) {
                Column(
                    Modifier.safeDrawingPadding().padding(horizontal = 16.dp, vertical = 12.dp),
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Row {
                        Text("Better Sheet", style = MaterialTheme.typography.headlineSmall)
                        TextButton(onClick = dispatchEvent) { Text("Event") }
                    }
                    Text("Points ${model.points}")
                    Text("Result ${model.outcome}")
                    Text(stringResource(R.string.resource_probe))
                    Row {
                        TextButton(onClick = model::award) { Text("Award") }
                        TextButton(onClick = model::evaluate) { Text("Rules") }
                        TextButton(onClick = model::invokeListener) { Text("Listener") }
                        TextButton(onClick = model::evaluateSignature) { Text("Signature") }
                    }
                    Row {
                        TextButton(onClick = model::runJob) { Text("Job") }
                        TextButton(onClick = model::resumeJob) { Text("Resume") }
                        TextButton(onClick = model::measureAgain) { Text("Measure") }
                        TextButton(onClick = { scope.launch { list.scrollToItem(6) } }) { Text("Scroll") }
                    }
                    Text("PID ${Process.myPid()} Activity $activityId Fragment $fragmentId")
                    Text("Model ${System.identityHashCode(model)} Compose $compositionId")
                    Text("Sheet ${System.identityHashCode(sheet)}")
                }

                BetterSheetHost(
                    state = sheet,
                    snapPoints = snapPoints,
                    behavior = SheetBehavior(scrimEnabled = false, dismissOnScrim = false),
                    bodyMode = SheetBodyMode.Fill,
                    surfaceModifier = Modifier.onSizeChanged { size ->
                        height = with(density) { size.height.toDp().value.toInt() }
                    },
                    header = {
                        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
                            PatchableHeading()
                            Text("Snap ${sheet.currentSnapPoint} • Height $height • Row ${list.firstVisibleItemIndex}")
                            OutlinedTextField(
                                value = model.draft,
                                onValueChange = { model.draft = it },
                                label = { Text("Draft") },
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                            )
                        }
                    },
                ) {
                    LazyColumn(
                        state = list,
                        modifier = Modifier.fillMaxSize(),
                        verticalArrangement = Arrangement.spacedBy(2.dp),
                    ) {
                        items(40) { index ->
                            Text("Item $index", Modifier.fillMaxWidth().padding(16.dp))
                        }
                    }
                }
            }
        }
    }
}
