# Abhify.AI 8.11.0: physical validation checklist

Use the files in `release/Abhify.AI-8.11.0`:
- Android: `android/Abhify.AI-8.11.0-debug.apk`. It installs over 8.2.x–8.10.x and keeps your data.
- Windows: `windows/installer/Abhify.AI-8.11.0-Setup.exe`. It upgrades in place; Windows SmartScreen may warn because the installer isn't signed.

Mark each line ✅ / ❌. For any ❌, write what you did and what you saw, and add a screenshot if possible.

## A. Install and upgrade
| # | Check | Windows | Android |
|---|---|---|---|
| A1 | Installs over the previous version without errors | | |
| A2 | Settings → About (or the title) shows 8.11.0 | | |
| A3 | Old chats, memories, goals and settings are still there | | |
| A4 | The app opens with no crash or blank screen | | |

## B. Weather (the original complaint was on Android)
| # | Check | Windows | Android |
|---|---|---|---|
| B1 | "What's the weather in <your city>?" answers in Chat with Now / Today and no website link | | |
| B2 | "Will it rain in <city> this evening?" shows "This evening (5–10 pm)" with a percentage | | |
| B3 | "Weather tomorrow in <city>" shows Tomorrow | | |
| B4 | With Wi-Fi/data off: it says it couldn't get the weather and doesn't guess | | |
| B5 | "Will it rain?" with no city: it asks which city | | |

## C. Files in Chat
| # | Check | Windows (paperclip button) | Android (+ button) |
|---|---|---|---|
| C1 | Attach a PDF: a summary appears automatically | | |
| C2 | Ask a follow-up ("what does page 2 say?"): the answer uses the file | | |
| C3 | Word (.docx), Excel (.xlsx) and PowerPoint (.pptx) each attach and summarise | | |
| C4 | Attach 2–3 files at once | | |
| C5 | An old .doc file is refused with "save as .docx" | | |
| C6 | Remove (✕) works; Cancel during a large file works | | |
| C7 | Windows only: with an online model chosen, attaching says files stay on this computer | | – |
| C8 | Android only: with an online model, it asks before sending the file | – | |

## D. Model switching by voice or text
| # | Check | Windows | Android |
|---|---|---|---|
| D1 | "Switch to Groq" (or another provider you have set up): it confirms and the next answer comes from it | | |
| D2 | "Back to my local model" (Android: "back to my phone model"): it confirms | | |
| D3 | "Use Gemini for this question: what is RAG?": it answers once, then the old model stays | | |
| D4 | "Switch to Claude" (not set up): it says it isn't set up and keeps the current model | | |
| D5 | Speak one of the above with the microphone: same result | | |

## E. Interrupt by speaking (needs a real speaker and microphone)
Start a voice conversation (Windows: the voice button in Chat, or Voice-first mode; Android: Talk). Ask something with a long answer.
| # | Check | Windows (laptop speakers) | Windows (headphones) | Android |
|---|---|---|---|---|
| E1 | While Abhi speaks, start talking: it stops within about half a second | | | |
| E2 | It answers your new question in the same conversation | | | |
| E3 | Abhi does NOT stop by itself while nobody talks (it doesn't hear its own voice) | | | |
| E4 | A cough or a door noise doesn't stop it | | | |
| E5 | With the setting off (Windows: Settings → Voice → Interrupt by speaking; Android: Allow interrupting), talking no longer interrupts | | | |

## F. Wake word
| # | Check | Windows (Vosk) | Android |
|---|---|---|---|
| F1 | Windows: Settings → Voice → Wake word → Engine: Vosk → Download completes (about 53 MB) | | – |
| F2 | Turn the wake word on: the "Listening for …" chip appears | | |
| F3 | Say "Hey Abhify" (or your assistant's name): Abhi starts listening | | |
| F4 | Normal talking or TV in the room doesn't trigger it within 5 minutes | | |
| F5 | Pause from the chip: it stops listening (the microphone indicator goes off) | | |
| F6 | Minimise the window (Windows): it stops listening; restore: it resumes | | – |

## G. General check
| # | Check | Windows | Android |
|---|---|---|---|
| G1 | Normal chat answers feel at least as fast as 8.10 | | |
| G2 | Home, Study, More and Settings open without errors | | |
| G3 | No unexpected microphone indicator when not in a voice conversation or wake word | | |
| G4 | Battery/CPU is not unusually high while idle (Android: check after 10 minutes) | | |

## Send back
The list with ✅/❌, the phone model and Android version, and the laptop's Windows version. Fixes will go into 8.11.1 (bug fixes only, no new features).
