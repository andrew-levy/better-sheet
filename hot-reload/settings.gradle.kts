pluginManagement {
    repositories {
        mavenCentral()
        google()
        gradlePluginPortal()
        maven("https://jitpack.io") {
            content { includeGroup("com.github.xception-hash.compose-hot-reload") }
        }
    }
    resolutionStrategy {
        eachPlugin {
            val version = requested.version ?: return@eachPlugin
            when (requested.id.id) {
                "dev.hotreload" -> useModule("com.github.xception-hash.compose-hot-reload:gradle-plugin:$version")
                "org.jetbrains.kotlin.plugin.compose" -> useModule("org.jetbrains.kotlin:compose-compiler-gradle-plugin:$version")
            }
        }
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        maven("https://jitpack.io") {
            content { includeGroup("com.github.xception-hash.compose-hot-reload") }
        }
    }
}

rootProject.name = "better-sheet-hot-reload"
include(":app", ":sheet")
