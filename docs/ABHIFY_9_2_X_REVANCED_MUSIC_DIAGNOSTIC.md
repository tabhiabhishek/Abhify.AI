# Abhify.AI 9.2.x: YouTube ReVanced Music Control, Diagnosis and Fix

Date: 2026-12-15. Installed build on the phone: **9.2.0-dev.2**. The fixes below are in the **source only**. No new APK has been built; that needs approval.

## 1. Evidence (owner's phone, Redmi K50i, HyperOS, Android 14, by ADB)

| Check | Finding |
|---|---|
| ReVanced package | **`app.revanced.android.youtube`**, launchable (`.revanced_original_1`); with `app.revanced.android.gms` (microG) |
| Original YouTube | `com.google.android.youtube`: installed and **not disabled** |
| Other players | `dev.skye.intertune` (InterTune), `com.miui.player` (Music), JioSaavn |
| Package visibility | Abhify **can see** ReVanced, InterTune and YouTube (through the manifest's narrow media-browser `<queries>`); **no manifest change needed** |
| "Play from search" | Accepted by YouTube, **ReVanced** and InterTune |
| ReVanced media session | Present and active, `PAUSED`, actions = 8631 = **stop, pause, play, previous, next, set rating, seek, play from URI** |
| Abhify's Notification access | **OFF**: enabled listeners were only Noisefit and a Xiaomi service |
| Log while the six sentences were typed | No line from Abhify or an app start (not conclusive; screenshot of the replies still requested) |

## 2. Root causes

1. **Music access off** in Android. Abhify can't see or control any session, so pause, resume, next and "what's playing" can't work. On HyperOS, the "Allow restricted settings" menu for an app installed from a file is often not shown.
2. **Wrong app:** a spoken name was matched on one word. "YouTube ReVanced" matched "YouTube", and the original YouTube is installed and enabled, so it opened the original.
3. **Apps not known by name** (InterTune, the Music player) weren't recognised in "open …".
4. **"resume playing"** (and "continue/keep/start playing") matched no rule and went to the AI.

## 3. Fixes (source)

| Fix | Where |
|---|---|
| Spoken names are matched against the label **and** package of the music apps Android already lets Abhify see. **Every** spoken word must match ("youtube revanced" → `app.revanced.android.youtube`). Several matches: the app playing, then one with a session, then an approved one, then the preferred one, then the best name match | `music/MusicCore.kt` (`KnownMusicApps.match`, `MusicCommandRouter.resolveApp/knows`) |
| Music apps found on the phone: apps that accept "play from search" plus media-browser apps named like a player (Telegram, browsers, Bluetooth left out). **No new permission or visibility** | `music/AndroidMusic.kt` (`installedMusicApps`) |
| "open <app>" recognises those apps | `MusicIntent.parse(…, knownApp)`, `ui/AppViewModel.kt`, `ui/VoiceState.kt` |
| "resume / continue / keep / start playing (the music)" = play | `MusicCore.kt` rules |
| The "no access" reply explains the restricted-settings step | `MusicCore.kt` |
| Settings → Music: the package is shown under apps with the same name (YouTube / ReVanced), and the last command's result ("Last result: …") from Chat or Settings | `ui/Music91.kt`, `ui/AppViewModel.kt` |

Unchanged: per-app Allow/Deny/Revoke bound to the signing certificate, no notification content read, nothing about songs saved or sent, plain "play music" never opens an app by itself, no confirmation without seeing the app play.

## 4. Turning on music access (owner, by ADB, reversible)

```
adb shell cmd notification allow_listener ai.abhify.android/ai.abhify.android.music.MediaSessionListener
adb shell cmd notification disallow_listener ai.abhify.android/ai.abhify.android.music.MediaSessionListener   (to undo)
```

## 5. Tests (SIMULATED, a fake platform with the phone's packages; not a device test)

`MusicReVanced92Test` (12): the six phone sentences; ReVanced never resolves to YouTube (both label variants); InterTune found, Telegram/settings not; plain "youtube" (original, then approved, then playing); play without access asked but not claimed; the restricted-settings reply; an approved ReVanced session resumed, paused, skipped and "what's playing" confirmed; approval bound to the right package; unsupported control said, not faked; opening never reported as playing; two playing sessions (asks unless named); matching rules. Together with `MusicControl91Test` (15) and `MusicFix92Test` (8): **35/35**.

## 6. Still needed on the phone (after a new build is approved)

1. Turn on music access (§4), then **Allow** ReVanced in Settings → Assistant & voice → Music.
2. The six sentences, plus "open intertune", "open jiosaavn", "open music player".
3. Check that "open youtube" opens YouTube and "open youtube revanced" opens ReVanced.
