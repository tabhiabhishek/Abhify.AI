# Abhify.AI: backups and recovery (10.1; Personal Recovery Kit in 10.4)

This page says how to make a backup you can trust, where the files are, how to restore, and what can and can't be recovered. It
covers the three independent apps: Windows, Android and Web. **Each one keeps its own data**, and a backup of one is restored
into the same kind of app.

> **The rule about passphrases:** a backup is encrypted with a passphrase you choose. **If you forget the passphrase, nobody
> can open that backup**: not you, not Abhify.AI, not support. No copy of the passphrase or key exists anywhere. Write it
> down and keep it somewhere safe, apart from the backup file.

---

## 1. Windows

### Make a backup
Go to Settings → **Privacy & data** → **System & your data**.

- **Backup now:** saves a backup in the app's backups folder.
- **Export:** saves a backup file where you choose (a USB drive, another disk).

Both ask for a passphrase of **at least 10 characters**, typed twice. What happens next:

1. Everything Abhify.AI keeps on this computer is collected: chats, memories, documents and their index, study, projects, settings and transcripts. Keys, tokens and passwords are never included.
2. The data is encrypted on this computer (`.abz`: AES-256-GCM, with a key made from your passphrase by PBKDF2-SHA-256 with 600,000 rounds).
3. The file is written under a temporary name, then **read back in full and checked**. Only then is it renamed and shown as saved. If the check fails, nothing is kept and the app says why.
4. An existing file is never overwritten: a second backup in the same minute gets `-2`, `-3`.

**Without encryption:** **Save without encryption…** is a separate choice, after a warning ("Anyone who gets this file can read your chats, memories and documents"). It makes a `.zip`. It is never used as a fallback.

### Where the files are
| What | Where |
|---|---|
| Your data | `%LOCALAPPDATA%\AbhifyAI\data\` |
| Backups you made | `%LOCALAPPDATA%\AbhifyAI\data\backups\abhify-backup-*.abz` (or `.zip` if you chose no encryption) |
| Safety copies (automatic, since 10.1 encrypted) | `data\backups\abhify-backup-pre-upgrade-*.abz` (made by the installer), `abhify-pre-schema-v*-*.abz` (the database, before a database update), `abhify-backup-pre-restore-*.abz` (your data before a restore), `abhify-pre-restore-*.abz` (the database, before a Data & Sync restore) |
| Keys and the network certificate | `%LOCALAPPDATA%\AbhifyAI\secrets\`: **never in a backup** |

**Safety copies are encrypted (10.1, owner decision)** with a key that Windows protects for your Windows account (DPAPI), so they need no passphrase.
- They open **only on this PC, under the same Windows account**. Another account, another PC or a reinstalled Windows can't open them; use a backup you made with a passphrase for that.
- Each copy is read back and checked before it counts. If it can't be encrypted, the step that needed it stops (the update's database step, the restore) and nothing is saved unencrypted.
- The key is in `secrets\safety-copies\` and is never in a backup. Don't delete that folder while you still need the copies.
- Copies made by earlier versions (`.zip`, `.db`, `pre-restore-<time>\` folders) stay as they were. They are listed as "not encrypted (made by an earlier version)". Note: the update **from 10.0.0 to 10.1** still makes a plain `.zip`, because the installer runs the old version's code for this step; every update after that makes an encrypted `.abz`.
- **Nothing is ever deleted automatically**; remove old copies yourself (Storage → Backups) when you no longer need them.

### Restore
1. Click **Restore…** and choose an `.abz` (enter its passphrase) or a `.zip`. Backups from earlier versions (`.zip`) still restore: this was tested with files made by running the 9.8.0 and 9.9.0 code.
2. The file is opened and checked, and the app shows **what it holds**: date, version, number of chats, messages, memories and document files, and whether it was encrypted. **Nothing has changed yet.**
3. Click **Restore on next start**, then restart Abhify.AI.
4. On that start, your current data is first saved as an encrypted safety copy (`abhify-backup-pre-restore-<time>.abz`), checked, and only then replaced. If that copy can't be made, the restore is cancelled and your data stays as it was (Backups shows why). **To undo the restore**, restore that safety copy (next section).

### Restore a safety copy (roll back)
1. Settings → System & data: each safety copy in the backup list has **Check & restore…** (or use Restore… and choose the file, leaving the passphrase empty).
2. The copy is opened with your Windows account and checked, and the app shows what it holds. A database-only copy (`pre-schema`, Data & Sync `pre-restore`) puts back the database alone; your documents and other files stay as they are.
3. Click **Restore on next start** and restart.

### A failed update or database update
- **The installer failed or was cancelled:** the old version is still installed (program files are replaced only after the pre-upgrade backup). Start Abhify.AI normally.
- **The new version misbehaves:** run the previous installer. Your data stays.
- **The new version updated the database:** an older app refuses to open a newer database. In the new version, restore the pre-upgrade safety copy (`abhify-backup-pre-upgrade-*`, Check & restore…, no passphrase needed) or the `abhify-pre-schema-v*` copy, then install the older version. Note: the update **from 10.0.0 to 10.1** still makes a plain `.zip`, because the installer runs the old version's code for this step; every update after that makes an encrypted `.abz`.
- **10.1 has no database update**, so going back to 10.0 needs no restore. Its new device-key table is simply ignored by 10.0.

### Move to a new PC
1. On the old PC, **Export** a backup (encrypted) to a USB drive.
2. Install Abhify.AI on the new PC, run the setup, then **Restore…** that file and restart.
3. Models are not in the backup: download them again in the setup.
4. Paired phones must be paired again: the keys are in `secrets\`, which is never in a backup.

### Encrypted sync to Google Drive (`.abx`) and its Recovery Key
The Data & Sync feature (since 7.2) makes `.abx` files with chats, memories and portable preferences. It is a separate, manual feature with its own **Recovery Key**, shown once when you create the sync vault.

- The Recovery Key opens what `.abx` holds. It does **not** open `.abz` backups, which have their own passphrase.
- If both the vault passphrase and the Recovery Key are lost, the `.abx` files can't be opened.

---

## 2. Android

### Make a backup
Go to More → **Backup & restore**.

1. Choose what to back up.
2. Enter a passphrase (**8+ characters**, required in 10.1).
3. Tap **Save to a file** and choose where it goes.

The file is written, then **read back and checked**: same bytes, opens with the passphrase, every table matches its checksum. Only then is it listed in History as "Saved and checked". If the check fails, nothing is recorded.

- **Encryption:** new files use AES-256-GCM, with a key made by PBKDF2-SHA-256 with 600,000 rounds. Files from 9.x (210,000 rounds) still open.
- **Save without encryption (file only):** a separate checkbox, with a warning shown when ticked.
- **Google Drive uploads:** always encrypted.
- **Scheduled backups:**
  - They are **always encrypted** and need a stored passphrase. Without one, nothing is written and the screen says "Scheduled backup paused: set a passphrase".
  - **Forget passphrase** pauses the schedule.
  - The stored passphrase is sealed by the phone's Keystore.
  - **Existing retention:** scheduled backups keep the newest N (1–30, default 5), and only files Abhify made for the schedule in that folder are removed. This was approved earlier and is unchanged. Manual backups are never removed.

### Restore
1. On the same screen, open a backup file and enter its passphrase.
2. The app checks it and shows what a restore would add. Restore **only adds**: nothing you have is overwritten or deleted.
3. Settings are restored only if you ask. Online-privacy switches are never turned on by a restore.

### Move to a new phone
1. Save a backup to a file and copy it to the new phone (or upload it to Drive, encrypted).
2. Install the same app on the new phone (same signing key), then restore.

For a reinstall or a new device, a **Personal Recovery Kit** (section 5) is the simplest: it holds everything and says how to restore it.

---

## 3. Web (the standalone browser app)

Go to Settings → **Privacy & data** → **System & your data** → **Backup of this browser**.

**Making a backup:**
- The file is encrypted with your passphrase (10+ characters since 10.4.0-dev.3, 600,000 rounds; files from 10.0 with 310,000 rounds still open).
- Before the download is offered, the file is opened again with the passphrase and compared.
- The connection to a computer (its address and key) is never in the file.

**Restoring:**
1. The file is opened first and the app shows its date and how many saved items, chat messages and memories it holds.
2. Before anything changes, a backup of what is in the browser now is downloaded.
3. New items are added; items that differ keep this browser's version (since 10.4.0-dev.3), and everything is written at once or not at all.
4. Only Abhify's own saved items are restored. **Never restored:** the connection to a computer, consents and online switches, and the privacy log. Those stay a fresh choice in each browser.

Downloaded AI models are not in the backup: download them again in the app.

---

## 4. Paired phones (the PWA on a phone, using the PC)
- **Pairing:** a one-time pairing code (15 minutes, single use) from Companion access. The phone's own key is never shown or put in a link.
- **Expiry:** a phone not used for **90 days** stops working and must be paired again. Its key renews itself every week.
- **A reused key:** if an old copy of a key is used after a renewal, the phone is stopped as a likely copied key. The PC lists it under **Expired or revoked** with the reason, and offers **Pair again**.
- **Moving or reinstalling the PC:** pair the phones again.
- **The local network:** served only over HTTPS, with this computer's own certificate. Compare the fingerprint shown on the PC the first time. **Make a new certificate** changes the fingerprint, and phones warn once more.

---

## 5. Personal Recovery Kit (10.4.0-dev.3, all three apps)

The kit is the backup to keep **offline, for a reinstall or a new device of the same kind**. Windows: Settings > System &
data > Personal Recovery Kit. Web: Settings > Privacy & Security. Android: More > Personal Recovery Kit.

**Making a kit.** Choose a folder, ideally on a USB drive (not inside the app's own folders or Windows). The app writes a
new kit folder (its name has the platform, date and time; an existing kit is never overwritten) with four files:

| File | What it is |
|---|---|
| `AbhifyAI_Encrypted_Backup.abk` | everything the app keeps, encrypted (the same format as that app's ordinary encrypted backup) |
| `AbhifyAI_Backup_Manifest.json` | dates, versions, counts and file checksums only: no personal content, no key |
| `AbhifyAI_Recovery_Guide.txt` | how to restore, to print and keep with the kit: never a key or password |
| `AbhifyAI_Integrity_Report.txt` | the checks made when the kit was written |

The kit is read back and opened again with the key before the app says it is ready. A kit that fails is removed.

**The Recovery Key.** By default the app makes a Recovery Key (36 characters in 9 groups), shows it **once**, and asks for
two of its groups back. Write it down or print it. Abhify keeps only its **Key ID** (8 characters), which is printed in
the guide so you can tell which key opens which kit. You can use your own passphrase (at least 12 characters) instead.
**If the key is lost, nobody can open the kit.** Keep the kit and the key in different places.

**Never in a kit:** online provider keys (add them again after a restore), phone pairings and companion access (pair
again), downloaded AI models, and the Windows search index (rebuilt by itself after a restore).

**Checking a kit.** *Check a kit* confirms that the four files are complete and unchanged (no key needed), and with the
key that the backup opens. *Kit details* shows what the manifest says. *Recovery guide* makes the guide again.

**Restoring after a reinstall** (same kind of app only: a Windows kit into Windows, and so on):
1. Install the app, then choose *Restore from a kit* and pick the kit folder (or its four files on the Web).
2. Every file is checked first. A changed, damaged or missing file, a wrong key, a kit from another platform or from a
   newer app version is refused, and nothing changes.
3. Enter the Recovery Key (or passphrase). The app shows what the kit holds.
4. - **Windows:** tick *I understand* to replace this app's data with the kit. An encrypted safety copy of the current data
     is made first (on a new install that holds no data yet, none is needed). The restore is applied when the app starts
     again, then search is rebuilt.
   - **Android:** what the kit holds is **added** (as an ordinary restore). A safety copy of the phone's data is saved to
     the folder you choose first. The kit's settings are used only if you choose them.
   - **Web:** new items are added and identical ones skipped. Items that differ keep this browser's version unless you
     tick *Use the kit's version* for that kind of data. A safety backup of the browser is downloaded first, and
     everything is written at once or not at all.
5. The kit itself is never changed, so it can be used again.
