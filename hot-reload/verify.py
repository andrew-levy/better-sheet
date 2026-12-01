#!/usr/bin/env python3
"""Run real source edits against a single installed Better Sheet demo."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
APP = "dev.better.sheet.hotreload"
KOTLIN = ROOT / "app/src/main/kotlin/dev/better/sheet/hotreload"
RULES = KOTLIN / "ReloadRules.kt"
SIGNATURE = KOTLIN / "SignatureRules.kt"
FIELD_RULES = KOTLIN / "FieldRules.kt"
HEADING = KOTLIN / "PatchableHeading.kt"
FRAGMENT = KOTLIN / "PlaygroundFragment.kt"
EVENT = KOTLIN / "PlaygroundEvent.kt"
DEBUG_APK = ROOT / "app/build/outputs/apk/debug/app-debug.apk"
MAIN_ACTIVITY = APP + "/.MainActivity"
SNAP_POINT = REPO / "better-sheet/src/main/java/dev/better/sheet/SheetSnapPoint.kt"
STRINGS = ROOT / "app/src/main/res/values/strings.xml"
NEW_RULE = KOTLIN / "NewRule.kt"
EXTRA_HEADING = KOTLIN / "ExtraHeading.kt"
RESULT = re.compile(r"(?m)^(hot-swapped:|interpreted:|resource-swapped:|(?:.* )?compile failed|cannot hot-swap:|recomposition failed:)(.*)$")


@dataclass(frozen=True)
class Edit:
    path: Path
    before: str
    after: str


@contextmanager
def patched(edits):
    touched = []
    try:
        for edit in edits:
            original = edit.path.read_text() if edit.path.exists() else None
            if original is None and edit.before:
                raise RuntimeError(f"Missing {edit.path.relative_to(REPO)}")
            if original is not None and (not edit.before or original.count(edit.before) != 1):
                raise RuntimeError(f"Expected the baseline in {edit.path.relative_to(REPO)}")
            updated = original.replace(edit.before, edit.after) if original is not None else edit.after
            edit.path.write_text(updated)
            touched.append((edit.path, original, updated))
        yield
    finally:
        conflicts = []
        for path, original, updated in reversed(touched):
            if not path.exists() or path.read_text() != updated:
                conflicts.append(str(path.relative_to(REPO)))
            elif original is None:
                path.unlink()
            else:
                path.write_text(original)
        if conflicts:
            raise RuntimeError(f"Concurrent edits preserved in {', '.join(conflicts)}")


class Device:
    def __init__(self, serial):
        self.command = ["adb", "-s", serial]
        self.dump_path = "/data/local/tmp/better-sheet-reload-" + str(os.getpid()) + ".xml"

    def adb(self, *args):
        result = subprocess.run(
            [*self.command, *args], check=True, capture_output=True, text=True, timeout=45
        )
        return result.stdout

    def snapshot(self):
        self.adb("shell", "uiautomator", "dump", self.dump_path)
        return list(ET.fromstring(self.adb("shell", "cat", self.dump_path)).iter("node"))

    def wait(self, predicate, description, *, seconds=45):
        deadline = time.monotonic() + seconds
        last = "no UI dump"
        while time.monotonic() < deadline:
            try:
                nodes = self.snapshot()
                texts = {node.get("text", "") for node in nodes}
                if predicate(texts):
                    return nodes
                last = ", ".join(sorted(texts - {""}))
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ET.ParseError) as error:
                last = str(error)
            if self.adb("shell", "pidof", APP, "||", "true").strip() == "":
                raise RuntimeError(f"The demo process exited while waiting for {description}")
            time.sleep(1)
        raise RuntimeError(f"Timed out waiting for {description}. Last observed UI: {last}")

    def tap(self, nodes, *, label=None, widget_class=None):
        node = next(
            (node for node in nodes if (
                node.get("text") == label if label is not None else node.get("class") == widget_class
            )),
            None,
        )
        if node is None:
            raise RuntimeError(f"Missing UI control {label or widget_class}")
        left, top, right, bottom = map(int, re.findall(r"\d+", node.get("bounds", "")))
        self.adb("shell", "input", "tap", str((left + right) // 2), str((top + bottom) // 2))

    def install_identity(self):
        package = self.adb("shell", "dumpsys", "package", APP)
        installed_at = re.search(r"(?m)^\s*lastUpdateTime=(.+)$", package)
        if not installed_at:
            raise RuntimeError("Android did not report an APK update time")
        apk = self.adb("shell", "pm", "path", APP).strip()
        pid = self.adb("shell", "pidof", APP).strip()
        if not pid or not apk:
            raise RuntimeError("The prepared app is no longer running")
        return apk, installed_at.group(1), pid


def text_of(nodes):
    return {node.get("text", "") for node in nodes}


def retained_state(nodes):
    texts = text_of(nodes)
    return tuple(next((text for text in texts if text.startswith(prefix)), None)
                 for prefix in ("PID ", "Model ", "Sheet "))


def sheet_position(texts):
    for text in texts:
        match = re.fullmatch(r"Snap (\w+) • Height (\d+) • Row (\d+)", text)
        if match:
            return match[1], int(match[2]), int(match[3])
    return "", 0, 0


class Watcher:
    def __init__(self, command, output):
        self.path = output
        self.stream = output.open("w")
        self.process = subprocess.Popen(command, stdout=self.stream, stderr=subprocess.STDOUT)
        try:
            self.wait_for(lambda log: "watching " in log, seconds=240)
        except Exception:
            self.close()
            raise

    def wait_for(self, match, offset=0, seconds=120):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            log = self.path.read_text(errors="replace")[offset:]
            result = match(log)
            if result:
                return result
            if self.process.poll() is not None:
                raise RuntimeError(f"Watcher exited with {self.process.returncode}.\n{log[-5000:]}")
            time.sleep(0.5)
        raise RuntimeError(f"No matching reload result.\n{log[-5000:]}")

    def reload(self, offset, *, compile_error=False):
        def match(log):
            results = list(RESULT.finditer(log))
            if compile_error:
                return next((item for item in results if "compile failed" in item[1]), None)
            return next(iter(results), None)

        result = self.wait_for(match, offset, seconds=75 if compile_error else 120)
        if compile_error or result[1] in ("hot-swapped:", "interpreted:", "resource-swapped:"):
            return result[0]
        raise RuntimeError(result[0])

    def offset(self):
        return len(self.path.read_text(errors="replace"))

    def close(self):
        self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.stream.close()


def run(host, log, *args):
    result = subprocess.run(
        [host, *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, timeout=480,
    )
    log.write_text(result.stdout)
    print(result.stdout, end="", flush=True)
    result.check_returncode()


def verify(device, watcher, probe_signature_removal):
    draft = "ReloadDraft231"
    nodes = device.wait(
        lambda texts: "Hot reload sheet" in texts and sheet_position(texts)[1] > 250,
        "the baseline sheet",
    )
    device.tap(nodes, widget_class="android.widget.EditText")
    device.adb("shell", "input", "text", draft)
    if "mInputShown=true" in device.adb("shell", "dumpsys", "input_method"):
        device.adb("shell", "input", "keyevent", "KEYCODE_BACK")
    nodes = device.wait(lambda texts: draft in texts and "Award" in texts, "the typed draft")
    device.tap(nodes, label="Scroll")
    nodes = device.wait(lambda texts: draft in texts and sheet_position(texts)[2] == 6,
                        "the draft and scrolled list")
    device.tap(nodes, label="Award")
    nodes = device.wait(lambda texts: "Points 1" in texts, "the baseline Kotlin result")
    identity = retained_state(nodes)
    if None in identity:
        raise RuntimeError(f"Incomplete baseline identities: {identity}")
    package_identity = device.install_identity()

    def expect(predicate, description):
        updated = device.wait(predicate, description)
        position = sheet_position(text_of(updated))
        current_identity = retained_state(updated)
        has_draft = draft in text_of(updated)
        if current_identity != identity or not has_draft:
            raise RuntimeError(
                f"{description} changed retained state from {identity} to {current_identity}. "
                f"Draft retained: {has_draft}"
            )
        if position[0] != "peek" or position[2] != 6:
            raise RuntimeError(f"{description} lost the snap point or scroll position: {position}")
        if device.install_identity() != package_identity:
            raise RuntimeError(f"{description} restarted the process or replaced the APK")
        return updated

    def action(button, expected):
        device.tap(device.wait(lambda texts: button in texts, button), label=button)
        return expect(lambda texts: expected in texts, expected)

    def apply(label, edits, check):
        offset = watcher.offset()
        with patched(edits):
            print(f"\n{label}", flush=True)
            print(watcher.reload(offset), flush=True)
            check()
            offset = watcher.offset()
        # Revert while keeping the same app and in-memory state for the next case.
        print("PASS " + label, flush=True)
        print("Restore " + watcher.reload(offset), flush=True)

    apply("Compose body and typography", [
        Edit(HEADING, 'Text("Hot reload sheet", style = MaterialTheme.typography.titleLarge)',
             'Text("Updated sheet", style = MaterialTheme.typography.titleMedium)'),
    ], lambda: expect(lambda texts: "Updated sheet" in texts, "the updated heading"))
    expect(lambda texts: "Hot reload sheet" in texts, "the restored heading")

    action("Event", "Result Sent Draft")
    apply("Logic called by the existing Fragment", [
        Edit(FRAGMENT, "PlaygroundEvent.Submit(EventMode.DRAFT)",
             "PlaygroundEvent.Submit(EventMode.PREVIEW)"),
    ], lambda: action("Event", "Result Sent Preview"))
    action("Event", "Result Sent Draft")

    apply("Existing enum method body", [
        Edit(EVENT, 'name.lowercase().replaceFirstChar { it.titlecase() }', '"Enum updated"'),
    ], lambda: action("Event", "Result Sent Enum updated"))
    action("Event", "Result Sent Draft")

    apply("Existing data-class event method body", [
        Edit(EVENT, 'fun label(): String = "Sent ${mode.label()}"',
             'fun label(): String = "Updated ${mode.label()}"'),
    ], lambda: action("Event", "Result Updated Draft"))
    action("Event", "Result Sent Draft")

    apply("Logic called by an existing ViewModel", [
        Edit(RULES, "fun pointsPerTap(): Int = 1", "fun pointsPerTap(): Int = 5"),
    ], lambda: action("Award", "Points 6"))

    baseline_height = sheet_position(text_of(nodes))[1]

    def geometry():
        device.tap(device.wait(lambda texts: "Measure" in texts, "Measure"), label="Measure")
        expect(lambda texts: abs(sheet_position(texts)[1] - baseline_height - 32) <= 1,
               "a 32 dp increase in the live Better Sheet height")

    apply("Existing Better Sheet library method", [
        Edit(SNAP_POINT, "return SheetSnapPoint(id, { height })",
             "return SheetSnapPoint(id, { height + 32.dp })"),
    ], geometry)

    apply("Existing Android string resource", [
        Edit(STRINGS, "Resource baseline", "Resource updated"),
    ], lambda: expect(lambda texts: "Resource updated" in texts, "the resource overlay"))

    offset = watcher.offset()
    with patched([Edit(RULES, "fun pointsPerTap(): Int = 1", "fun pointsPerTap(): Int = missingReloadProbe")]):
        print(watcher.reload(offset, compile_error=True), flush=True)
        action("Award", "Points 7")
    # A revert to last-good bytecode can legitimately be a no-op. A different
    # valid edit below must apply to prove the watcher recovered.
    apply("Compile-error recovery", [
        Edit(RULES, "fun pointsPerTap(): Int = 1", "fun pointsPerTap(): Int = 3"),
    ], lambda: action("Award", "Points 10"))

    action("Job", "Result Running")
    apply("Resume a job that was suspended before reload", [
        Edit(RULES, 'return "Job baseline"', 'return "Job resumed after reload"'),
    ], lambda: action("Resume", "Result Job resumed after reload"))

    def run_updated_job():
        action("Job", "Result Running")
        action("Resume", "Result Job updated")

    extended = [
        ("Add a composable and its call site", [
            Edit(EXTRA_HEADING, "", 'package dev.better.sheet.hotreload\n\nimport androidx.compose.material3.Text\nimport androidx.compose.runtime.Composable\n\n@Composable\ninternal fun ExtraHeading() { Text("New composable") }\n'),
            Edit(HEADING, 'style = MaterialTheme.typography.titleLarge)', 'style = MaterialTheme.typography.titleLarge)\n    ExtraHeading()'),
        ], lambda: expect(lambda texts: "New composable" in texts, "the added composable")),
        ("Retained listener lambda", [
            Edit(RULES, '"$prefix baseline"', '"$prefix updated"'),
        ], lambda: action("Listener", "Result Listener updated")),
        ("Suspend function called after reload", [
            Edit(RULES, 'return "Job baseline"', 'return "Job updated"'),
        ], run_updated_job),
        ("New method in a loaded class", [
            Edit(RULES, 'fun label(): String = "Rule baseline"',
                 'fun label(): String = addedLabel()\n\n    private fun addedLabel(): String = "Added method"'),
        ], lambda: action("Rules", "Result Added method")),
        ("New class and updated caller", [
            Edit(NEW_RULE, "", 'package dev.better.sheet.hotreload\n\ninternal class NewRule {\n    fun label(): String = "Added class"\n}\n'),
            Edit(RULES, 'fun label(): String = "Rule baseline"', 'fun label(): String = NewRule().label()'),
        ], lambda: action("Rules", "Result Added class")),
        ("Add a compatible overload and switch the caller", [
            Edit(SIGNATURE, 'fun label(): String = "Signature baseline"',
                 'fun label(): String = "Signature baseline"\n\n    fun label(prefix: String): String = "$prefix overload"'),
            Edit(SIGNATURE, "fun invoke(): String = rules.label()", 'fun invoke(): String = rules.label("Reloaded")'),
        ], lambda: action("Signature", "Result Reloaded overload")),
    ]
    failures = []
    for label, edits, check in extended:
        try:
            apply(label, edits, check)
        except (RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            failures.append(label)
            print(f"FAIL {label}: {error}", flush=True)
            # Let the watcher consume the source revert before the next case.
            time.sleep(3)
    if failures:
        raise RuntimeError("Extended cases failed: " + ", ".join(failures))

    expect(lambda texts: "Hot reload sheet" in texts, "the sheet after the source restores")

    if probe_signature_removal:
        apply("Replace a method signature and recompile its caller", [
            Edit(SIGNATURE, 'fun label(): String = "Signature baseline"',
                 'fun label(prefix: String): String = "$prefix signature"'),
            Edit(SIGNATURE, "fun invoke(): String = rules.label()", 'fun invoke(): String = rules.label("Reloaded")'),
        ], lambda: action("Signature", "Result Reloaded signature"))

    # This comes last because retiring an added field requires a new baseline.
    action("Measure", "Result Field baseline")
    offset = watcher.offset()
    with patched([
        Edit(FIELD_RULES, 'fun next(): String = "Field baseline"',
             'private var count: Int = 0\n\n    fun next(): String {\n        count++\n        return "Field $count"\n    }'),
    ]):
        print("\nAdd a writable field to a retained object", flush=True)
        print(watcher.reload(offset), flush=True)
        action("Measure", "Result Field 1")
        action("Measure", "Result Field 2")
        print("PASS Add a writable field to a retained object", flush=True)


def benchmark_redeploy(device, output):
    # The watcher is stopped before changing the loaded types' structure.
    _, _, previous_pid = device.install_identity()
    baseline_event = '''    PREVIEW;

    fun label(): String = name.lowercase().replaceFirstChar { it.titlecase() }
}

internal sealed interface PlaygroundEvent {
    data class Submit(val mode: EventMode) : PlaygroundEvent {
        fun label(): String = "Sent ${mode.label()}"
    }
}'''
    updated_event = baseline_event.replace("    PREVIEW;", "    PREVIEW, PUBLISHED;").replace(
        "val mode: EventMode)", "val mode: EventMode, val revision: String)"
    ).replace('"Sent ${mode.label()}"', '"Sent ${mode.label()} • $revision"')
    with patched([
        Edit(EVENT, baseline_event, updated_event),
        Edit(FRAGMENT, "PlaygroundEvent.Submit(EventMode.DRAFT)",
             'PlaygroundEvent.Submit(EventMode.PUBLISHED, "Revision 2")'),
    ]):
        start = time.monotonic()
        run(str(ROOT / "gradlew"), output / "redeploy-build.log", ":app:assembleDebug")
        built = time.monotonic()
        print(device.adb("install", "-r", str(DEBUG_APK)), end="")
        installed = time.monotonic()
        device.adb("shell", "am", "force-stop", APP)
        launch = device.adb("shell", "am", "start", "-W", "-n", MAIN_ACTIVITY)
        launched = time.monotonic()
        (output / "redeploy-launch.log").write_text(launch)

        nodes = device.wait(lambda texts: "Event" in texts, "the redeployed Fragment")
        device.tap(nodes, label="Event")
        device.wait(lambda texts: "Result Sent Published • Revision 2" in texts,
                    "the new enum entry and event payload")
        if device.install_identity()[2] == previous_pid:
            raise RuntimeError("Expected a new process after redeploy")
        print(
            "PASS Incremental redeploy without clean: "
            f"build {built - start:.1f}s, install {installed - built:.1f}s, "
            f"launch {launched - installed:.1f}s, total {launched - start:.1f}s",
            flush=True,
        )


def probe_schema_change(device, host, profile, output, label, edits, expected):
    # Each probe starts with the original APK and a separate watcher because
    # restoring the edited source can itself require a redeploy.
    run(host, output / f"{label}-prepare.log", "prepare", *profile)
    watcher = Watcher([host, "watch", *profile], output / f"{label}-watch.log")
    try:
        nodes = device.wait(lambda texts: "Event" in texts, f"{label} baseline")
        device.tap(nodes, label="Event")
        device.wait(lambda texts: "Result Sent Draft" in texts, f"{label} original event")
        before = device.install_identity()
        offset = watcher.offset()
        with patched(edits):
            result = watcher.wait_for(RESULT.search, offset)
            print(f"{label}: {result[0]}", flush=True)
            if result[1] == "cannot hot-swap:":
                nodes = device.wait(lambda texts: "Event" in texts, f"{label} retained screen")
                device.tap(nodes, label="Event")
                device.wait(lambda texts: "Result Sent Draft" in texts, f"{label} retained event")
                if device.install_identity() != before:
                    raise RuntimeError(f"{label} replaced the app while rejecting the change")
                print(f"REDEPLOY {label}: rejected live and retained the original app", flush=True)
            elif result[1] in ("hot-swapped:", "interpreted:"):
                try:
                    nodes = device.wait(lambda texts: "Event" in texts, f"{label} patched screen", seconds=12)
                    device.tap(nodes, label="Event")
                    device.wait(lambda texts: expected in texts, expected, seconds=12)
                    if device.install_identity() != before:
                        raise RuntimeError("the APK or process changed")
                except RuntimeError as error:
                    crash_log = device.adb("logcat", "-d", "-b", "crash")
                    (output / f"{label}-crash.log").write_text(crash_log)
                    print(f"REDEPLOY {label}: engine accepted the patch, but {error}", flush=True)
                    for line in crash_log.splitlines():
                        if "FATAL EXCEPTION" in line or "Exception:" in line or "Fatal signal" in line:
                            print(line, flush=True)
                else:
                    print(f"PASS {label}: changed event worked in the original process", flush=True)
            else:
                raise RuntimeError(f"Unexpected compiler or reload result for {label}: {result[0]}")
    finally:
        watcher.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path, help="Path to the 0.2.0 bin/cli launcher")
    parser.add_argument("--serial", default=os.environ.get("ANDROID_SERIAL"))
    parser.add_argument("--probe-signature-removal", action="store_true",
                        help="Also attempt replacement of an existing method descriptor, which may close the app")
    parser.add_argument("--benchmark-redeploy", action="store_true",
                        help="Also time a warm debug build, install, and restart after a structural edit")
    parser.add_argument("--output", type=Path, default=ROOT / "build/verification")
    options = parser.parse_args()
    output = options.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    dirty = subprocess.check_output([
        "git", "status", "--porcelain", "--",
        *[str(path.relative_to(REPO)) for path in (RULES, SIGNATURE, FIELD_RULES, HEADING, SNAP_POINT, STRINGS, NEW_RULE, EXTRA_HEADING, FRAGMENT, EVENT)],
    ], cwd=REPO, text=True)
    if dirty:
        raise RuntimeError("Use a clean checkout for the files edited by this verifier:\n" + dirty)
    serial = options.serial or subprocess.check_output(["adb", "get-serialno"], text=True).strip()
    device = Device(serial)
    host = str(options.cli.resolve(strict=True))
    # Select the isolated Gradle project and keep its temporary profile separate
    # from the developer's normal hot-reload profiles.
    os.environ["HOTRELOAD_CONFIG_DIR"] = str(output / "profiles")
    profile = ["--profile", "better-sheet-check"]
    run(host, output / "configure.log", "configure", "--project", str(ROOT),
        "--save-as", "better-sheet-check", "--device", serial, "--variant", "debug")
    run(host, output / "profile.log", "config", "show", *profile)
    run(host, output / "prepare.log", "prepare", *profile)
    run(host, output / "doctor.log", "doctor", *profile)
    device.adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
    device.adb("shell", "wm", "dismiss-keyguard")
    watcher = None
    try:
        watcher = Watcher([host, "watch", *profile], output / "watch.log")
        verify(device, watcher, options.probe_signature_removal)
        if options.benchmark_redeploy:
            watcher.close()
            watcher = None
            benchmark_redeploy(device, output)
            probe_schema_change(device, host, profile, output, "enum-entry", [
                Edit(EVENT, "    PREVIEW;", "    PREVIEW, PUBLISHED;"),
                Edit(FRAGMENT, "PlaygroundEvent.Submit(EventMode.DRAFT)",
                     "PlaygroundEvent.Submit(EventMode.PUBLISHED)"),
            ], "Result Sent Published")
            probe_schema_change(device, host, profile, output, "event-constructor", [
                Edit(EVENT, "val mode: EventMode)", 'val mode: EventMode, val revision: String)'),
                Edit(EVENT, '"Sent ${mode.label()}"', '"Sent ${mode.label()} • $revision"'),
                Edit(FRAGMENT, "PlaygroundEvent.Submit(EventMode.DRAFT)",
                     'PlaygroundEvent.Submit(EventMode.DRAFT, "Revision 2")'),
            ], "Result Sent Draft • Revision 2")
            run(host, output / "restore-prepare.log", "prepare", *profile)
    except Exception:
        try:
            crash_log = device.adb("logcat", "-d", "-b", "crash")
            (output / "crash.log").write_text(crash_log)
            if crash_log.strip():
                print("\n".join(crash_log.splitlines()[-80:]), flush=True)
            with (output / "screen.png").open("wb") as screen:
                subprocess.run([*device.command, "exec-out", "screencap", "-p"], stdout=screen, timeout=20)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
            print(f"Couldn't capture Android diagnostics: {error}", file=sys.stderr)
        raise
    finally:
        if watcher:
            watcher.close()
        device.adb("shell", "rm", "-f", device.dump_path)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as error:
        sys.exit(str(error))
