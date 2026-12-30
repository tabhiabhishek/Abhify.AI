plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

// Optional GPU backend. CPU is the supported baseline; Vulkan is built only when asked for
// (-Pabhify.vulkan=true) and is used at run time only after the per-device check passes.
val vulkan = (findProperty("abhify.vulkan") as String?).toBoolean()
// A local llama.cpp checkout (same pinned commit) can replace the download: -Pabhify.llamaDir=D:/AndroidDev/src/llama.cpp
val llamaDir = findProperty("abhify.llamaDir") as String?

android {
    namespace = "ai.abhify.android"
    compileSdk = 36
    ndkVersion = "28.2.13676358"

    defaultConfig {
        applicationId = "ai.abhify.android"      // permanent once released: updates need the same id and signing key
        minSdk = 29                              // Android 10, see docs/ANDROID_APP.md "Minimum Android version"
        targetSdk = 36
        versionCode = 10050001                    // major*1000000 + minor*10000 + patch*100 + stage (dev.N = N, rc.N = 50+N, final = 99)
        versionName = "10.5.0-dev.1"                    // 9.9.0 final = 9090099 (Multimodal 2.0: text in images, transcripts, charts, search with times), 2026-12-28; 9.8.0 final = 9080099 (Learning & Career: four-button review, course practice interviews, job check against My skills, Learning progress), 2026-12-23; 9.7.0 final = 9070099 (Agent Workspace: plans, approvals, agents read with permission, create after the exact list, Speed check), 2026-12-22; 9.6.0 final = 9060099 (personal context from earlier chats, memory checks, Hindi/Hinglish replies, Home cards, last working model, Storage), 2026-12-21; 9.3.0 final = 9030099 (9.1/9.2 line released: Adaptive AI, music control, knowledge graph, background Hey Abhi, Storage & data, models by name, cloud help, conversation reliability; Stop watchdog; music buttons without access), 2026-12-18; 9.2.0-dev.9 = 9020009 (conversation reliability R1-R5: orb status, echo answers, clean model history, Stop keeps the answer, "already using"), 2026-12-18; 9.2.0-dev.8 = 9020008 (switch to a phone model by name; cloud help asked each time; storage tips; emulator fixes), 2026-12-16; 9.2.0-dev.7 = 9020007 (UI regression fixes: fades on sideways rows, Text size bar fits, sizes and dates on one line, Web toast width), 2026-12-16; 9.2.0-dev.6 = 9020006 (UI audit: compact Settings with folding parts and one-row choices; tidier Tasks, Search, History, Sync, Privacy, Models; Web/desktop badge contrast), 2026-12-16; 9.2.0-dev.5 = 9020005 (background "Hey Abhi" with FOREGROUND_SERVICE_MICROPHONE, off by default; "play <song> on <app>"; volume by voice), 2026-12-16; 9.2.0-dev.4 = 9020004 (music: "hai abhi" greetings, speech spellings of ReVanced, "music app"; 9.2 What's new card on Home), 2026-12-16; 9.2.0-dev.3 = 9020003 (music: apps by full name incl. YouTube ReVanced, InterTune; resume playing; search: Ask every time, firewall fixes, SearXNG removed), 2026-12-15; 9.2.0-dev.2 = 9020002 (audit fixes: natural music commands, YouTube, play-from-search; Settings "Jump to"), 2026-12-15; 9.2.0-dev.1 = 9020001 (Phase 2 Adaptive AI + Phase 3 knowledge graph; development candidate), 2026-12-15; 9.1.0-dev.1 = 9010001 (Adaptive AI, music control; development candidate), 2026-12-14; 9.0.0 stable (instant model picker, Android compact layout, What's new card; Windows/Web: speak while writing, interrupt any spoken answer, speech model choice), 2026-12-04; 8.12.0 = 8120099 (premium look and feel: Today tiles, settings categories, accent colours, voice favourites, Jarvis-like voice, notices, skeletons), 2026-12-03; 8.11.1 = 8110199 (Windows fixes: silent microphone recovery, natural-voice downloads via the system proxy + Import; Android code unchanged), 2026-12-03; 8.11.0 = 8110099 (files in Chat, model switching by voice/text, barge-in, Vosk wake word on Windows, weather from data), 2026-12-03; 8.10.0 = 8100099 (optimized 29 MB build, tablet rail, compact Home, premium polish, mic in Chat), 2026-12-03; 8.9.0 = 8090099 (natural voice on request, Friend mode, app guide, online fallback/backup, check-in, quality pass), 2026-12-02; 8.8.1 = 8080199 (review fixes, regex speed-ups, living aurora, dynamic pages, More tidy), 2026-12-02; 8.8.0 = 8080099 (8.3 weekly progress + top 3, 8.4 learning path, 8.5 connections, 8.6 routines, 8.7 transcripts (Windows), 8.8 speed by model + adaptive AI), 2026-12-02; 8.2.1 = 8020199 (foundation: phone model offer by total memory, screen tests, CI, no default user name, backup note), 2026-12-02; 8.2.0 = 8020099 (audit: one name per thing, calmer Home, pinnable shortcuts, launcher = every page, tour), 2026-12-01; 8.1.1 = 8010199; 8.1.0 = 8010099 (logo look); 8.0.1-dev.1 = 8000101; 8.0.0 = 8000099 (7.9 Multimodal, 8.0 Personal AI OS); 7.8.0-dev.1 = 7080001; 7.5.0-dev.1 = 7050001; 7.4.0-dev.1 = 7040001; 7.3.2-dev.1 = 7030201; 7.3.0-dev.1 = 7030001; 7.2.1 final = 7020199
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        // Signed-update source and trusted public key(s) "keyId=base64,...". Empty = updates not configured
        // (the owner decides the host and creates the production key; nothing is preset here).
        buildConfigField("String", "UPDATE_URL", "\"${findProperty("abhify.updateUrl") ?: ""}\"")
        buildConfigField("String", "UPDATE_KEYS", "\"${findProperty("abhify.updateKeys") ?: ""}\"")
        // Online server (accounts, sync, online AI). Empty = none; the user can enter one in the app. Never a guessed URL.
        buildConfigField("String", "CLOUD_URL", "\"${findProperty("abhify.cloudUrl") ?: ""}\"")

        externalNativeBuild {
            cmake {
                arguments += listOf(
                    "-DCMAKE_BUILD_TYPE=Release",
                    "-DANDROID_STL=c++_shared",
                    "-DABHIFY_VULKAN=${if (vulkan) "ON" else "OFF"}",
                )
                if (llamaDir != null) arguments += "-DFETCHCONTENT_SOURCE_DIR_LLAMA_CPP=$llamaDir"
                if (vulkan) {
                    (findProperty("abhify.vulkanArgs") as String?)?.split(' ')?.filter { it.isNotBlank() }?.let { arguments += it }
                }
            }
        }
    }

    buildTypes {
        debug {
            ndk { abiFilters += listOf("arm64-v8a", "x86_64") }   // x86_64 only so emulators can run UI tests
            // 7.0.0 is the released version name. An internal build adds a suffix with -Pabhify.versionSuffix=-internal.7.1-dev.1
            // (written only to build/internal/); the release build passes nothing, so the APK reads exactly "7.0.0".
            versionNameSuffix = (findProperty("abhify.versionSuffix") as String?) ?: ""
        }
        // 8.10: the build for owners' phones: library code and unused resources shrunk (R8), arm64 only, signed with the same
        // development certificate as debug so it installs over earlier builds. Abhify's own code is kept (proguard-rules.pro).
        create("optimized") {
            initWith(getByName("debug"))
            isDebuggable = false
            isMinifyEnabled = true
            isShrinkResources = true
            // -Pabhify.emuAbi adds x86_64 only for testing the shrunk build on an x86 emulator; phone builds stay arm64-only
            ndk { abiFilters.clear(); abiFilters += listOf("arm64-v8a") + (if (project.hasProperty("abhify.emuAbi")) listOf("x86_64") else emptyList()) }
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.getByName("debug")
            matchingFallbacks += listOf("debug")
        }
        release {
            isMinifyEnabled = false
            ndk { abiFilters += listOf("arm64-v8a") }
            // No release signing config here on purpose: a production key is the owner's decision.
        }
    }

    externalNativeBuild {
        cmake {
            path("src/main/cpp/CMakeLists.txt")
            version = "3.31.6"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlin { jvmToolchain(17) }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging {
        // Extracted on install: llama.cpp finds its CPU variants (libggml-cpu-*.so) by scanning nativeLibraryDir.
        jniLibs { useLegacyPackaging = true }
    }

    testOptions {
        unitTests.isReturnDefaultValues = false
        unitTests.isIncludeAndroidResources = true          // 8.2.1: the screen tests render real resources (fonts, icons)
        unitTests.all { t ->
            // 8.2.1: screen tests (ui/screens) run only on request: ./gradlew testDebugUnitTest -Pscreens
            // (they download the Robolectric Android runtime once; the normal suite stays fast and offline)
            if (project.hasProperty("screens")) {
                t.filter.includeTestsMatching("ai.abhify.android.screens.*")
                t.systemProperty("roborazzi.test.record", "true")
                t.systemProperty("robolectric.pixelCopyRenderMode", "hardware")
            } else t.exclude("**/screens/**")
        }
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.activity.compose)
    // 6.1 cleanup: lifecycle-viewmodel-compose removed (no viewModel() call or import; AndroidViewModel comes from lifecycle)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.material3)
    // 6.1 cleanup: ui-tooling-preview removed (no @Preview anywhere)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.androidx.work.runtime.ktx)
    implementation(libs.androidx.core.splashscreen)
    implementation(libs.play.services.auth)      // Google Drive sign-in: official Authorization API, scope drive.file only
    implementation("com.alphacephei:vosk-android:0.3.47@aar")   // 7.1.0 offline wake word (owner-approved; Apache-2.0); model downloaded only on request
    implementation("net.java.dev.jna:jna:5.13.0@aar")            // required by Vosk (Apache-2.0/LGPL dual licence)
    implementation(libs.mlkit.text.recognition)  // on-device OCR, Latin script, bundled model (images never leave the phone)
    implementation(libs.mlkit.text.recognition.devanagari)  // 9.9 (owner decision D4): Hindi (Devanagari) text in images, bundled model, on the phone
    implementation(libs.pdfbox.android) {       // PDF text extraction on the phone (Apache-2.0)
        exclude(group = "org.bouncycastle")      // only for certificate-encrypted PDFs; v1.72 has known CVEs. Such PDFs get a clear message.
    }

    testImplementation(libs.junit)
    testImplementation(libs.json)                // real org.json for JVM tests (Android's is a stub there)
    testImplementation(libs.kxml2)               // real XML pull parser for the news feed tests
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.sqlite.jdbc)         // runs the v5 migration SQL on a real SQLite in JVM tests
    // 8.2.1 screen tests (test-only; not in the app): Robolectric renders Compose screens on the JVM, Roborazzi saves PNGs
    testImplementation(libs.robolectric)
    testImplementation(libs.roborazzi)

    androidTestImplementation(libs.androidx.test.junit)
    androidTestImplementation(libs.androidx.test.runner)
}
