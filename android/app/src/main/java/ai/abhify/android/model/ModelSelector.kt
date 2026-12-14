package ai.abhify.android.model

/** What the app knows about this phone, read at run time (DeviceProbe), never assumed from the model name. */
data class DeviceInfo(
    val sdkInt: Int,
    val release: String,
    val manufacturer: String,
    val model: String,
    val socModel: String,
    val abis: List<String>,
    val totalRamMb: Int,
    val availRamMb: Int,
    val lowMemory: Boolean,         // the system says memory is low right now
    val isLowRamDevice: Boolean,    // Android Go / "low RAM" class device
    val freeStorageMb: Long,
    val cpuCores: Int,
    val cpuFeatures: Set<String>,   // from /proc/cpuinfo: asimddp (dot product), i8mm, sve, sve2, fphp ...
    val vulkanVersion: String?,     // from PackageManager features, null if none
    val thermalStatus: Int,         // PowerManager.THERMAL_STATUS_* (0 = none)
    val batteryPercent: Int? = null,  // 7.0.2: BatteryManager; null = not reported
    val charging: Boolean? = null,
)

sealed class Compatibility {
    data class Ok(val model: CatalogModel, val warnings: List<String>) : Compatibility()
    data class No(val model: CatalogModel, val reasons: List<String>) : Compatibility()
}

/** Pure decision logic, unit-tested. Android OS support (can the app run) is separate from model support (can this model run). */
object ModelSelector {
    const val PRIMARY_ABI = "arm64-v8a"
    private const val STORAGE_HEADROOM_MB = 300L     // keep the phone usable after the download
    private const val OS_MEMORY_MARGIN_MB = 600      // what Android and other apps need on top of the model
    /** 7.0.2: RAM that must stay for Android and other apps after the model is loaded, for a model to be RECOMMENDED. */
    const val STABLE_RESERVE_MB = 3500
    const val MIN_WORKING_MB = 700                   // 9.0: chat memory + work buffers, never assumed smaller than this
    const val LITE_FROM_MB = 2500                    // 9.0: models this large load lite (see [lite])

    /** Can the app itself work on this phone (independent of any model)? null = yes, else the reason. */
    fun appUnsupportedReason(d: DeviceInfo): String? = when {
        d.sdkInt < 29 -> "Abhify needs Android 10 or newer (this phone has Android ${d.release})."
        d.abis.none { it == PRIMARY_ABI || it == "x86_64" } ->
            "This phone's processor (${d.abis.joinToString()}) is 32-bit only; the on-device AI needs a 64-bit (arm64) processor."
        else -> null
    }

    fun check(m: CatalogModel, d: DeviceInfo, installed: Boolean = false): Compatibility {
        val no = mutableListOf<String>()
        val warn = mutableListOf<String>()
        if (d.sdkInt < m.minSdk) no += "${m.name} needs Android API ${m.minSdk}+."
        if (d.abis.none { it in m.abis }) no += "${m.name} has no build for ${d.abis.joinToString()}."
        if (d.totalRamMb < m.minTotalRamMb)
            no += "${m.name} needs at least ${gb(m.minTotalRamMb)} of RAM; this phone has ${gb(d.totalRamMb)}."
        if (!installed && d.freeStorageMb < m.sizeMb + STORAGE_HEADROOM_MB)
            no += "Not enough free storage: ${m.name} needs ${m.sizeMb + STORAGE_HEADROOM_MB} MB, ${d.freeStorageMb} MB free."
        if (d.isLowRamDevice && m.estimatedRuntimeMb > 1024) no += "${m.name} is too large for a low-RAM (Android Go) phone."
        if (no.isEmpty()) {
            if (d.availRamMb < workingMb(m) + OS_MEMORY_MARGIN_MB)
                warn += "Only ${d.availRamMb} MB of memory is free right now; close other apps before starting the AI."
            else if (tight(m, d.availRamMb))                                 // 9.0: fine, but Android may close background apps
                warn += "Fits this phone. Android may close apps in the background to make room; the first answer can take longer."
            if (d.lowMemory) warn += "Android reports low memory right now."
            if (d.thermalStatus >= 3) warn += "The phone is hot; answers will be slow until it cools down."
            if (d.batteryPercent != null && d.batteryPercent < 20 && d.charging == false)
                warn += "Battery is at ${d.batteryPercent} %: downloading and running the AI use a lot of power; plug in the charger."
        }
        return if (no.isEmpty()) Compatibility.Ok(m, warn) else Compatibility.No(m, no)
    }

    /**
     * 7.0.2: a STABLE model is recommended, not simply the largest that fits: the best compatible model that still leaves
     * [STABLE_RESERVE_MB] of RAM for Android and other apps, fits in the memory free right now (plus a margin), and only
     * while the phone isn't overheating. If none is comfortable, the smallest compatible model. The user can still pick
     * any other compatible model.
     */
    fun comfortable(m: CatalogModel, d: DeviceInfo): Boolean =
        d.totalRamMb - m.estimatedRuntimeMb >= STABLE_RESERVE_MB && d.availRamMb >= m.estimatedRuntimeMb + OS_MEMORY_MARGIN_MB && d.thermalStatus < 3

    /**
     * 8.0 Home notification: a BETTER catalog model for this phone, or null. Only one that passes every [check], is
     * [comfortable] right now, is not installed, and is larger (more capable) than the active model, which must itself be in
     * the verified catalog. Nothing is downloaded here.
     */
    fun upgrade(catalog: ModelCatalog, d: DeviceInfo, installedIds: Set<String>, activeId: String?): CatalogModel? {
        val current = catalog.models.firstOrNull { it.id == activeId } ?: return null
        return catalog.models.asSequence()
            .filter { it.id !in installedIds && it.minTotalRamMb > current.minTotalRamMb && it.phoneValidated }   // 9.0
            .filter { fits(it, d) }
            .maxByOrNull { it.minTotalRamMb }
    }

    /**
     * 8.2.1: does [m] suit this phone for a recommendation? Compatible, leaves [STABLE_RESERVE_MB] of the phone's TOTAL memory
     * for Android and other apps, and the phone isn't hot. Unlike [comfortable] it ignores the memory that happens to be free
     * this second (that changes all the time and kept hiding the 1.5B offer on phones that run it well); free memory is still
     * checked right before loading ([loadBlocker]).
     */
    fun fits(m: CatalogModel, d: DeviceInfo): Boolean =
        check(m, d) is Compatibility.Ok && d.totalRamMb - m.estimatedRuntimeMb >= STABLE_RESERVE_MB && d.thermalStatus < 3

    /** 8.2.1: a larger model that is ALREADY installed and fits, while a smaller one is active (offer to switch, no download). */
    fun switchTo(catalog: ModelCatalog, d: DeviceInfo, installedIds: Set<String>, activeId: String?): CatalogModel? {
        val current = catalog.models.firstOrNull { it.id == activeId } ?: return null
        return catalog.models.asSequence()
            .filter { it.id in installedIds && it.id != activeId && it.minTotalRamMb > current.minTotalRamMb && it.phoneValidated }
            .filter { fits(it, d) }
            .maxByOrNull { it.minTotalRamMb }
    }

    /** 8.2.1: the best model for this phone (the one the model list marks "Best for this phone"), or null. */
    fun best(catalog: ModelCatalog, d: DeviceInfo): CatalogModel? =
        catalog.models.filter { it.phoneValidated && fits(it, d) }.maxByOrNull { it.minTotalRamMb }
            ?: catalog.models.filter { it.phoneValidated && check(it, d) is Compatibility.Ok }.minByOrNull { it.minTotalRamMb }   // a small phone: the smallest that runs

    fun recommend(catalog: ModelCatalog, d: DeviceInfo): Compatibility? {
        val ok = catalog.models.filter { it.phoneValidated }.map { check(it, d) }.filterIsInstance<Compatibility.Ok>()   // 9.0: measured models only
        return ok.filter { comfortable(it.model, d) }.maxByOrNull { it.model.minTotalRamMb } ?: ok.minByOrNull { it.model.minTotalRamMb }
    }

    /** 7.0.2: how the model will run. GPU (Vulkan) only after that model passed the on-phone GPU test (GpuPolicy); else CPU. */
    fun executionMode(d: DeviceInfo, gpuValidated: Boolean): String = when {
        gpuValidated -> "GPU (Vulkan ${d.vulkanVersion ?: ""}), validated for this model".replace("  ", " ")
        d.vulkanVersion != null -> "CPU (${threads(d.cpuCores)} threads); this phone reports Vulkan ${d.vulkanVersion}, used only after a per-model GPU test passes"
        else -> "CPU (${threads(d.cpuCores)} threads); no Vulkan reported"
    }

    /**
     * Memory check right before loading (state changes after the download). null = fine.
     * 9.0: the model file is memory-mapped, so Android can drop and reload those pages, and "free" memory as Android reports
     * it leaves out what background apps hold (Android closes them for the app on screen). Only the part that can't be
     * given back (chat memory and work buffers, at least [MIN_WORKING_MB]) must fit in the memory free right now; the
     * total-RAM check in [check] still stops models that are too big for the phone.
     */
    fun loadBlocker(m: CatalogModel, availRamMb: Int): String? {
        val need = workingMb(m) + OS_MEMORY_MARGIN_MB / 2
        return if (availRamMb < need)
            "Not enough free memory to start ${m.name} (${availRamMb} MB free, about $need MB needed). Close other apps and try again."
        else null
    }

    /** 9.0: memory a model needs beyond its (memory-mapped) file: chat memory and work buffers. */
    fun workingMb(m: CatalogModel): Int = maxOf(m.estimatedRuntimeMb - m.sizeMb, MIN_WORKING_MB)

    /** 9.0: true when starting [m] may make Android close background apps (shown as a note, never a block). */
    fun tight(m: CatalogModel, availRamMb: Int): Boolean = availRamMb < m.estimatedRuntimeMb + OS_MEMORY_MARGIN_MB / 2

    /** 9.0: large models load "lite": smaller work buffers and an 8-bit chat memory (about half the memory). */
    fun lite(m: CatalogModel): Boolean = m.estimatedRuntimeMb >= LITE_FROM_MB

    /** 9.0: first context size for a new install: 1024 for large models on phones under 10 GB (the user can change it). */
    fun startContext(m: CatalogModel, d: DeviceInfo): Int =
        if (lite(m) && d.totalRamMb < 10_000 && 1024 in m.contextOptions) 1024 else m.defaultContext

    /** Threads: the big cores only. Using every core (incl. little cores) is usually slower on phones. */
    fun threads(cpuCores: Int): Int = when {
        cpuCores >= 8 -> 4
        cpuCores >= 6 -> 4
        cpuCores >= 4 -> 2
        else -> 1
    }

    private fun gb(mb: Int) = "%.1f GB".format(mb / 1024.0)
}
