package ai.abhify.android.hub

import ai.abhify.android.agent.OsCore
import ai.abhify.android.ui.MainActivity
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.util.TimeZone
import java.util.concurrent.TimeUnit

/**
 * 8.0 habit reminders on this phone: a habit can have a reminder time ("HH:MM", Goals & habits). While any habit has one,
 * a WorkManager job checks every 15 minutes (inexact: Android may delay it to save battery) and posts one notification per
 * due habit: the time has passed today, the habit is due today and not checked off yet, and it wasn't reminded yet today.
 * Rules in [OsCore.dueReminders] (shared with Windows and the Web app). Uses the already-declared POST_NOTIFICATIONS only
 * (nothing is shown while notifications are off); no AI, no network. No habit with a reminder: the job is cancelled.
 */
class HabitReminderWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result { runCatching { HabitReminders.check(applicationContext) }; return Result.success() }
}

object HabitReminders {
    const val EXTRA_OPEN_GOALS = "open_goals"
    private const val WORK = "abhify-habit-reminders"
    private const val CHANNEL = "habit_reminders"
    private const val PREFS = "habit_reminders"
    private const val FIRED = "fired"

    private fun offsetMin(now: Long) = TimeZone.getDefault().getOffset(now) / 60_000
    fun hasAny(habits: List<Map<String, Any?>>) = habits.any { it["archived"] != true && !(it["remind"] as? String).isNullOrEmpty() }

    /** Starts the 15-minute check while any habit has a reminder; cancels it otherwise. Safe to call often. */
    fun schedule(context: Context) {
        val app = context.applicationContext
        val any = runCatching { hasAny(HubStore(app.filesDir).habits()) }.getOrDefault(false)
        val wm = WorkManager.getInstance(app)
        if (any) wm.enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.KEEP, PeriodicWorkRequestBuilder<HabitReminderWorker>(15, TimeUnit.MINUTES).build())
        else wm.cancelUniqueWork(WORK)
    }

    /** The reminders due now; marks them as reminded for today (each one once a day). */
    @Synchronized fun takeDue(context: Context, now: Long = System.currentTimeMillis()): List<Map<String, Any?>> {
        val app = context.applicationContext
        val off = offsetMin(now)
        val today = HubCore.today(now, off)
        val nowMin = (Math.floorMod(now + off * 60_000L, HubCore.DAY) / 60_000L).toInt()
        val prefs = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val fired = OsCore.pruneFired(prefs.getStringSet(FIRED, emptySet()).orEmpty().toList(), today)
        val due = OsCore.dueReminders(HubStore(app.filesDir).habits(), today, nowMin, fired)
        prefs.edit().putStringSet(FIRED, (fired + due.map { it["key"] as String }).toSet()).apply()
        return due
    }

    fun check(context: Context) {
        val app = context.applicationContext
        if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(app, android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val due = takeDue(app)
        if (due.isEmpty()) return
        val nm = app.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CHANNEL, "Habit reminders", NotificationManager.IMPORTANCE_DEFAULT))
        val open = PendingIntent.getActivity(app, 8001, Intent(app, MainActivity::class.java).putExtra(EXTRA_OPEN_GOALS, true)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        due.forEach { r ->
            runCatching {
                nm.notify((r["key"] as String).hashCode(), NotificationCompat.Builder(app, CHANNEL).setSmallIcon(android.R.drawable.ic_dialog_info)
                    .setContentTitle("Habit reminder: ${r["title"]}").setContentText("It's ${r["time"]}. Check it off in Goals & habits when it's done.")
                    .setContentIntent(open).setAutoCancel(true).build())
            }
        }
    }
}
