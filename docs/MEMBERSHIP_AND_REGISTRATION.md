# Paired devices: membership and registration

Abhify.AI on Windows stores **one person's** data. There are no user accounts. What the PC manages is **devices** that may use it
from a phone or tablet browser (the PWA). This page describes those rules as of 10.1. The code is in `backend/membership.py`
and `backend/companion.py`.

## Roles
| Role | Who | May use |
|---|---|---|
| **This computer** (owner) | requests from the PC itself (loopback, no forwarding headers) | everything |
| **owner_device** | the owner's own phones | chat, news, questions, quizzes, voice, documents, memories, preferences, history, progress. **Never:** admin actions (backups, restore, models, moving data, settings of the PC), and **deleting all chats or all memories** (10.1); deleting one item is allowed |
| **member** (guest) | someone else's phone | news, interview questions, quizzes, voice transcription, and a guest chat that never sees the owner's memories, documents or history and saves nothing |

Every route is checked on the PC (`companion.check` plus `local_only` on admin routes). A test lists what each role can reach,
and any new route is local-only until it is added to a list on purpose.

## Registration modes
- **Invite-only (default):** a device needs a single-use invitation made on the PC (valid 1 hour to 30 days, guest or owner device).
- **Public:** anyone who can reach the PC may register as a **guest** (never as an owner device). It can be switched only on the PC, after an explicit confirmation. Switching back deletes nothing.

## Pairing (10.1)
- **Turn on** and **Pair one of my devices** make a **one-time pairing code**:
  - valid **15 minutes** and **single use**;
  - stored only as a SHA-256 hash.
- **Redeeming the code:** the phone opens `…/#invite=<code>`, and the page removes the code from the address bar at once. In the same request, the phone receives its own key.
- **The key itself:**
  - 192 bits, stored on the PC as a hash;
  - **never shown and never put in a link**;
  - not written to logs, error messages or status answers. The logs also mask bare provider keys.
- **Older pairings:** `#pair=<token>` links from before 10.1, and keys typed in Settings, keep working.

## How long a device works (10.1)
- **90 days without use:**
  - a device that hasn't connected for 90 days stops working and is told why;
  - devices paired before 10.1 got a full 90 days from the update;
  - a guest's fixed end date (default 30 days) still applies as well.
- **Weekly renewal:**
  - once its key is more than 7 days old, the device swaps it for a new one in the background;
  - the old key keeps working for **5 minutes** (other open tabs), then stops;
  - if an old key is used after that, the device is **stopped as a likely copied key**;
  - a renewal never extends a fixed end date.
- **The PC's device list:**
  - active devices show "last used" and when they stop if unused;
  - **Expired or revoked** shows why each device stopped (not used for 90 days / an old copy of its key was used / removed by you / access period ended) and offers **Pair again**.
- **Revoking:** **Revoke** (one device) and **Turn off** (all devices and open invitations) act at once. Rows are kept for the record.
- **Storage:** these rules use an additive side table, `member_tokens`. The database schema version is unchanged (v7), so 10.0 can still open the database.

## Limits
- **Pairing attempts:**
  - limited per client and globally;
  - the client is the real network address; a forwarded-for header counts only when the request comes from the PC itself (Tailscale Serve);
  - the table is capped at 10,000 entries.
- **Per paired device, per minute:** chat 30, voice 20, uploads 10. Over the limit, the device gets `429` with `Retry-After` and a plain message.
- **Requests from the PC itself are never limited.**

## The connection
- **Tailscale Serve (recommended):** HTTPS with a valid certificate, reachable only by your own devices. Requests arriving through Tailscale count as remote.
- **Home network (10.1):**
  - served **only over HTTPS**, with a certificate this PC makes for itself: ECDSA P-256, 2 years, renewed when the PC's address changes;
  - the phone warns once, and the user compares the **SHA-256 fingerprint** shown on the PC;
  - plain HTTP is never served on the network; it stays on `127.0.0.1` for the PC itself;
  - phones paired over the old `http://` address pair again once.
- **Ollama** is never exposed; it stays on `127.0.0.1:11434`.

See also [MOBILE_INSTALLATION.md](MOBILE_INSTALLATION.md) and [ABHIFY_RECOVERY_PROCEDURE.md](ABHIFY_RECOVERY_PROCEDURE.md).
