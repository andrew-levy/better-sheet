# Better Sheet hot reload

This Android demo compiles the live Better Sheet sources from `../better-sheet/src/main/java`. The app shows a real inline sheet with a draft, scroll position, named snap point, and identity markers for the Activity, ViewModel, Compose root and sheet state. The isolated build pins a toolchain tested by the reload engine. Better Sheet's normal build and publishing use the repo root.

## Run the demo

Use JDK 21, Android SDK Platform 36, Build Tools 36.0.0 and an API 30+ arm64 or x86-64 device or emulator. Put ADB on your PATH and set `ANDROID_HOME` to your SDK. Download `cli.zip` from [Compose Hot Reload for Android 0.2.0](https://github.com/xception-hash/compose-hot-reload/releases/tag/0.2.0) and unpack it. Set `HOTRELOAD_CLI` to the absolute path of its `bin/cli` launcher. The engine documents JBR 21 for the CLI.

From this directory:

```sh
"$HOTRELOAD_CLI" configure --project "$PWD" --save-as better-sheet-demo --variant debug
"$HOTRELOAD_CLI" config show --profile better-sheet-demo
"$HOTRELOAD_CLI" start --profile better-sheet-demo
```

The profile should list `:app` and `:sheet`. Start builds and installs the baseline when needed. Wait for `watching` before saving. Open the draft and use **Scroll** to move the live list to row 6. Try a visual change in `PatchableHeading.kt`, then make `pointsPerTap()` return 5 in `ReloadRules.kt`. **Award** invokes the patched method on the existing ViewModel. For a cross-module change, add `32.dp` to the return resolver in `SheetSnapPoint.fixed()`. **Measure** recreates the snap point from the edited library method, and the sheet reports its new height.

## Verify on Android

From a clean checkout with the demo device connected:

```sh
python3 verify.py --cli "$HOTRELOAD_CLI"
```

The verifier prepares a new debug baseline, seeds the draft and scroll, then edits the source and checks visible results and retained state. It compares the APK path and update time, PID, Activity, ViewModel, Compose root, sheet identity, snap ID, and scroll position. Source edits are restored after each case. Run only one verifier in a checkout. A result log and a screenshot on failure are written under `build/verification/`.

| Case | What the verifier tries |
| --- | --- |
| Compose body and typography | Change a live leaf composable while the draft and scrolled sheet stay open |
| Existing ViewModel logic | Change how many points a button awards on each call |
| Better Sheet library | Change the height returned by the library's fixed snap-point factory |
| Android resources | Replace the value of an existing `res/values` string |
| Compile-error recovery | Preserve the last valid app while broken Kotlin is saved, then apply a corrected body |
| Added composable | Create a second composable and call it from the live sheet header |
| Retained callback | Edit the body of an already registered Kotlin lambda |
| Suspend logic | Edit a suspend method, then start and complete it |
| Suspended work | Start a job, edit its method while it waits for **Resume**, then check the result |
| New method | Add a method to a loaded class and invoke it through a retained instance |
| New class | Add a Kotlin source file and update an existing caller in the same batch |
| Compatible refactor | Add an overload and update the caller while keeping the original descriptor |
| Added field | Add a writable counter field to an existing object and increment it twice |

The verifier prints PASS after each visible result and state check. The field probe runs last because removing a field needs a newly prepared baseline. The separate `--probe-signature-removal` option tries deleting an existing method descriptor while recompiling its caller. A direct signature replacement closed the app in the initial Android 15 run. Broader edits depend on ART and the engine's interpreter. Constructors and incompatible fields or continuations can require a rebuild. Editing a state-owning Compose subtree can reset its local state. Manifest and newly allocated Android resource IDs require deployment. See [the engine's limits](https://github.com/xception-hash/compose-hot-reload#7-limitations).
