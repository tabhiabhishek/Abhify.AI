# Abhify.AI on Android and iPhone

> **10.1:** this page is about the **browser app (PWA)** that a phone opens from your computer. The Android app (APK, since 3.x) is a
> separate, independent app: it runs on the phone and never connects to the computer. What changed in 10.1 for the PWA:
> pairing uses a **one-time code** (15 minutes, single use), a paired phone's key **stops after 90 days without use** and renews
> itself weekly, and the local network is served **only over HTTPS** with this computer's own certificate. See
> [ABHIFY_RECOVERY_PROCEDURE.md](ABHIFY_RECOVERY_PROCEDURE.md) and [MEMBERSHIP_AND_REGISTRATION.md](MEMBERSHIP_AND_REGISTRATION.md).

On phones, Abhify.AI is a **Progressive Web App (PWA)**; there is **no APK and no iOS app**. The full app (Ollama models, ChromaDB, Whisper, the Python backend) runs on a **computer**, and the phone connects to it (Mode B). Since 2.0.0-dev.7 the phone can also run a **small AI model on its own** with no computer at all (Mode C, *Abhify Lite*: [ON_DEVICE_AI.md](../ABHIFY_UPDATE_HISTORY.md)).

## The three modes

| | Mode A: Windows computer | Mode B: phone connected to your computer | Mode C: phone on its own (Abhify Lite) |
|---|---|---|---|
| Where the AI runs | This PC | Your PC | **This phone's GPU** (small model, in the browser) |
| Chat, memory | ✅ full | ✅ via your PC | ✅ on the phone (one-time ~0.7–0.9 GB download, then offline) |
| Search your documents | ✅ | ✅ via your PC | ❌ |
| News, interview questions, quizzes | ✅ live | ✅ live | Saved copies and built-in samples only |
| Your data lives on | This PC | Your PC (the phone sends questions and receives answers) | The phone's browser storage |
| Setup | Windows installer | Companion access + HTTPS (below) | Open the PWA over HTTPS → Settings → *This device* |

The app never claims the AI runs on your phone unless you chose *This device* and the model is actually loaded. In Mode B the status bar shows exactly one of these (2.0.0-dev.3):

| Status bar | Meaning | What to do |
|---|---|---|
| **AI ready · runs on your computer** | Paired, your PC is reachable, Ollama and the model are ready | Nothing |
| **Not paired** | This phone has no access token | Open the pairing link from your PC, or enter the token in Settings |
| **Not paired · access token rejected** | The token is wrong, or was replaced or turned off on the PC | Pair again from the PC |
| **Companion access is off on your computer** | Your PC answers, but companion access is turned off | Turn it on on the PC |
| **Computer connected · Ollama not running** | Paired and reachable, but Ollama isn't running on the PC | Start Ollama on the PC |
| **Computer connected · AI model not installed** | Paired and reachable, but setup isn't finished on the PC | Finish the setup wizard on the PC |
| **Paired · your computer isn't reachable** | A token is saved, but the PC can't be reached | Check the PC is on, Abhify.AI is running, same Wi-Fi or Tailscale |
| **Connection to your computer lost · retrying** | It was connected, and the connection dropped | Wait; it re-checks every 30 s and when the app comes back to the foreground |
| **Offline mode** | The phone itself has no network | Saved content only |

Whenever the AI isn't usable, a banner under the header explains why.

## Mode B: use Abhify.AI from your phone

### Step 1: turn on companion access (on the computer)
1. In Abhify.AI on the PC, open Settings → **System & data** → **Companion access** → **Turn on**.
2. A **one-time pairing code** is shown (10.1). It works **once**, for **15 minutes**, and only a hash of it is stored. The
   phone exchanges it for its own key, which is never shown and never put in a link. Later: **Pair one of my devices** makes a new code.
3. Turning companion access on does **not** make the PC listen on your network. Tailscale (Option 2) needs nothing more.
   For your home network only, choose **Allow local-network access (HTTPS)…** and restart Abhify.AI (Option 1).
   - Windows Firewall may then ask whether to allow Python on **private networks**. Allow private, not public.

What changes, and what doesn't:
- Every API call from another device must carry the token. Wrong or missing tokens get `401`.
- **A token only opens your own content:** chat, news, interview questions, quizzes, voice, your documents, memories, preferences, chat history and progress.
- **Everything else stays limited to the PC (`403`), even with a valid token:** system diagnostics, model setup, backups and restore, moving data, the knowledge-folder and watcher controls, update checks, the API docs, and any route added in the future.
- Responses to a phone never contain the token hash, your Windows user name or folder paths. The knowledge folder is shown by name only.
- **Ollama is never exposed.** It keeps listening on its own `127.0.0.1:11434`.
- **Turn it off** at any time with **Turn off**, which revokes every paired device.
- **A phone that isn't used for 90 days stops working** and says so ("This device wasn't used for 90 days. Pair it again from
  the computer."). Its key renews itself every week; if an old copy of a key is used after that, the device is stopped as a
  likely copied key. The PC lists stopped devices under **Expired or revoked**, with the reason and **Pair again**.
- Deleting **all** chats or **all** memories works only on the PC; a phone can still delete one item.

### Step 2: connect the phone

**Option 1: home Wi-Fi (HTTPS with this computer's own certificate, 10.1).** After **Allow local-network access (HTTPS)…**
and a restart, Companion access shows an address like `https://192.168.1.20:8443` and a **certificate fingerprint**
(`AB12 CD34 …`). On the phone, open `https://192.168.1.20:8443/#invite=<pairing code>`.
- **The browser warns** ("Your connection is not private"), because the certificate was made by your PC, not by a public
  authority. **Never accept a certificate warning without checking it.** Check the fingerprint every time the warning appears:
  1. On the PC, keep Companion access open: it shows the **certificate fingerprint (SHA-256)**, e.g. `AB12 CD34 …`.
  2. On the phone, open the certificate details from the warning page (Chrome on Android: tap **Not secure** or the warning
     icon next to the address → **Certificate is not valid** → the **SHA-256 fingerprint**).
  3. Compare **every group** of the two fingerprints.
  4. **Only if they match exactly**, continue (*Advanced* → *Proceed to …*).
  5. **If they differ, or the browser doesn't let you see the fingerprint, don't continue.** Check that you typed the address
     the PC shows. A different fingerprint can mean another device on the network is answering. Use Tailscale (Option 2)
     instead, which needs no warning at all.
  - The warning appears again after **Make a new certificate**, when the PC's address changes, or when the browser forgets
    the choice. Each time, compare again: the fingerprint changes only in the first two cases, and the PC then shows the new one.
- Plain HTTP is **no longer served on the network**: `http://<PC-address>:8000` works only on the PC itself.
- **Limits of a self-made certificate** (browser rules, not Abhify.AI settings):
  - **Microphone:** the browser may refuse voice input; type instead, or use Tailscale.
  - **Install app (PWA):** Chrome may offer only *Add to Home screen* (a shortcut that opens in the browser) instead of a full
    install, and Safari on iPhone may not keep the page working offline. Chat, news, quizzes and documents work either way.
  - For the microphone and a full install, use Tailscale (Option 2), which has a valid certificate.

#### Re-pairing a phone that used the old `http://` address (10.1)
Phones paired before 10.1 over `http://<PC-address>:8000` stop reaching the PC, because the network address is now HTTPS.
Their old key is not moved to the new address. Tailscale-paired phones (Option 2) keep working and need nothing.
1. On the PC: Settings → System & data → **Companion access** → **Pair one of my devices**. A one-time code (15 minutes) is shown.
2. On the phone, open the **new** `https://…:8443/#invite=<code>` address shown on the PC, and check the fingerprint as above.
3. The phone gets a new key. On the PC, the old entry for that phone can be revoked under **Paired devices**.
4. If you had installed the app from the old `http://` address, remove that home-screen icon and install again from the
   `https://` address (Step 3).
- The certificate is renewed when the PC's address changes or 30 days before it ends (it lasts 2 years); **Make a new
  certificate** does it on request. After that the fingerprint changes and the phone warns once more.
- Old `#pair=<token>` links and a token typed in Settings still work, so nothing already paired breaks.

**Option 2: recommended, private HTTPS with Tailscale (free).**
1. Install [Tailscale](https://tailscale.com/download) on the PC and on the phone, and sign in to the same account on both.
2. On the PC, run `tailscale serve --bg 8000` (use the port from the tray tooltip if Abhify.AI had to choose another one). Tailscale shows an address like `https://your-pc.tailnet-name.ts.net`.
3. On the phone, open `https://your-pc.tailnet-name.ts.net/#invite=<pairing code>` within 15 minutes.

What this gets you:
- valid HTTPS, so the app can be installed and the microphone works
- it works away from home
- it's reachable **only by your own devices**: nothing is opened to the internet
- requests arriving through Tailscale are treated as remote, so they need the token, and admin actions stay blocked

> **Do not** forward port 8000 on your router, and don't publish the backend with a public tunnel. The token protects the API, but the app isn't designed to face the open internet.

### Step 3: install the app on the phone
- **Android (Chrome):** open the HTTPS address, tap **⋮** → **Install app** (or **Add to Home screen**).
- **iPhone/iPad (Safari, iOS 16.4+):** open the HTTPS address **in Safari**, tap **Share** → **Add to Home Screen**. Other iOS browsers can't install web apps.

The installed app opens full-screen with the Abhify.AI icon. The phone's key stays in that browser's storage (with HTTPS and the app's Content-Security-Policy, scripts from other sites can't read it). If the phone clears website data, pair again with a new pairing code.

### Documents from the phone
A web app **cannot scan the phone's folders**. Use **Chat → 📎 Add file** to pick a PDF, `.txt` or `.md` file. It's uploaded to your PC's knowledge base. The watched knowledge folder (M2) is a feature of the PC.

## Mode C: phone without your computer
**With Abhify Lite (2.0.0-dev.7):** Settings → Where the AI runs → **This device**. After a one-time, confirmed model download, chat and memories work on the phone with no computer and no network. Requirements, sizes, privacy and limits: [ON_DEVICE_AI.md](../ABHIFY_UPDATE_HISTORY.md).

In either mode, the installed PWA opens offline (the app shell is cached) and shows:
- the last news it loaded, labelled with its age
- saved interview questions and quizzes, or built-in samples

Document search and live content need Mode B. Quiz answers given offline are queued and synced the next time the phone reaches your PC.

## Deploying the PWA over HTTPS
Two supported ways:
- **Same origin (simplest):** the backend serves the PWA, and HTTPS comes from Tailscale Serve, as above.
- **Static hosting:** publish `frontend/` on any HTTPS static host (GitHub Pages, Netlify, Cloudflare Pages). Users enter their PC's HTTPS address and token in Settings.
  - Add the host's origin to `CORS_ORIGINS` on the PC.
  - The static host never sees user data: the app talks directly to the user's own PC.

HTTPS is mandatory for install and microphone access everywhere except `http://localhost` on the PC itself.

## Why no APK or iOS app (yet)
- A real Android app would need either an on-device model runtime (for example llama.cpp/MLC with a 1–3B model), embeddings, a vector store and a rewrite of the Python backend for mobile, or simply a wrapper around this same PWA.
- A wrapper adds nothing over **Install app** and would be misleading as "an APK".
- iOS distribution additionally needs an Apple developer account and App Store review.

A native mobile build is a separate project, not part of this release.

## Privacy summary
- Nothing is sent to any central server: there is none.
- In Mode B the phone sends your questions to **your** PC and receives answers. Your memories, documents and chat history stay on the PC.
- The phone's browser stores only preferences, cached content, the access token and the offline queue. Remove them with your browser's "clear site data".

## Offline on the phone: what is and isn't possible (2.0.0-dev.6)
The phone app is a **PWA**: a web page with an offline cache. It **does not** contain Python, Ollama or any AI model, and Abhify.AI does not install them on the phone.

| On the phone, without the PC | Works? |
|---|---|
| Open the app from the home screen (cached app shell) | ✅ |
| Saved news (with its age), saved interview questions and quizzes, built-in samples | ✅ |
| Quiz answers (queued, sent when the PC is reachable again) | ✅ |
| Chat, document search, memories, voice | ❌ needs the PC, **unless** Abhify Lite is set up: then chat and memories work on the phone (2.0.0-dev.7); document search and private voice still need the PC |
| Access to phone folders or files without you picking them | ❌ never (browsers don't allow it, and Abhify.AI doesn't try) |

Further limits:
- **Storage:** browsers may clear PWA storage when space is low (especially on iPhone after weeks without use). If that happens, pair again.
- **Fully offline AI on a phone:** available as Abhify Lite in the PWA since 2.0.0-dev.7 (small model; chat and memories only; [ON_DEVICE_AI.md](../ABHIFY_UPDATE_HISTORY.md)). Not yet tested on a real phone.
- **Nothing moves between devices automatically.** Any future sync would be a separate, optional feature.
