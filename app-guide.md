# Abhify.AI app guide

The built-in guide Abhi uses to answer questions about the app. One section per feature. "keys:" lists the words that
find a section. The same file is used on Windows, Web and Android.

## About Abhify.AI
keys: abhify, about abhify, version, private, offline, platforms, what can you do
Abhify.AI is a private personal AI that runs on your own device: a Windows app, an Android app and a Web app. They are separate: nothing syncs between them automatically. Abhi is the assistant's name (you can rename it). Chats, memories and documents stay on the device. If you allow an online provider in the Privacy Center, it gets only your current question (and public live results it needs), never your chats, memories, documents or name (the AI Privacy Firewall).

## Chat and models
keys: chat, model, models, ollama, qwen, llama, switch, default, answer, mode, focus, stop, regenerate
Chat answers with the AI on your device: Ollama models on Windows, the phone model on Android, WebLLM in the browser. Pick the model from the chip above the chat box, or say "change the model". Chat modes (Coding, Learning, Career, Research, Quick, Deep, Planning, Creative) are next to the model; Auto picks one. Stop, Regenerate, Copy and Read aloud are under each answer. Download or remove models in AI models.

## Personality and answer style
keys: personality, friend, companion, style, tone, detail, depth, language, hindi, english, hinglish, casual
Settings → Answer style. Personality: Assistant (default) or Friend (warm, casual, replies in your language and mix: Hindi, English or Hinglish). Android also has Patient tutor, Concise, Interview coach and Socratic. Detail, technical depth, explanation style and a preferred language are added to every answer; Auto adds nothing.

## Voice and natural voice
keys: voice, speak, speech, talk, microphone, mic, read aloud, natural, piper, female, male, wake word, voice-first
Tap the microphone to talk. Windows recognises speech on the computer (Whisper; download it once in Settings → Voice). Natural voice (Windows): Settings → Voice & speech → Natural voice: download a Hindi or English, female or male voice (Piper; runs on the computer), then turn on "Use the natural voice". Voice-first mode keeps listening after each answer until you say "stop". Android uses the phone's speech engine; the Talk chip has a "Keep listening" switch.

## Memory
keys: memory, memories, remember, forget, personal, review
Memory saves things you ask Abhi to remember and uses only the relevant ones in answers. Open Memory to see, edit, pin or delete them; a weekly review suggests what to keep. Turn memory off in Memory or Settings. Online providers never get your memories (the AI Privacy Firewall).

## Knowledge and documents
keys: knowledge, documents, document, pdf, files, folder, upload, search, semantic, rag, index
Windows: Knowledge watches a folder you choose and indexes PDFs, notes and (since 10.5) Word, PowerPoint and Excel files so chat can answer from them, with sources; a file that looks like it holds a password or key is skipped. Android: Knowledge has Documents (import PDFs, Word files or photos), Saved items and Projects; Knowledge Center has semantic search and corrections. Search by meaning needs the small embedding model.

## Transcribe audio or video
keys: transcribe, transcript, audio, video, recording, mp3, mp4, subtitles, scenes
Windows: Knowledge > Transcribe audio or video. Uses the speech model on the computer; the file isn't kept. Choose the language, and for a video tick "also find the scenes". Then Save to Transcripts, ask Abhi about it, copy or download it. Phone: Transcripts > Transcribe a recording or video works on Android 13 or later when the phone's own on-device recognizer accepts audio files; other phones add a subtitle file instead. The Web app adds subtitle files.

## Transcripts
keys: transcripts, subtitles, srt, vtt, sections, timestamps, keep transcripts
Transcripts keeps text and times only, never audio, after you allow "Keep transcripts you save" in the Privacy Center. Open one to see its sections, search it (each match shows its time), export .srt, .vtt or .md, ask about it in chat, or add it to Knowledge. With "Search my transcripts" on, search finds lines with their times and answers cite them.

## Files in Chat
keys: attach, attachment, attached, paperclip, docx, xlsx, pptx, csv, excel, powerpoint, word file, spreadsheet, summarise file, summarize file
Attach files right in Chat: the paperclip button (Windows) or + (Android). PDF, Word (.docx), text, Markdown, CSV, Excel (.xlsx) and PowerPoint (.pptx); old .doc files aren't supported (save as .docx). Up to 5 files. Abhi reads them on your device, summarises them at once and answers follow-up questions with page, section, sheet or slide references. Windows keeps attached files for 24 hours or until you remove them or delete the chat; they are not added to Knowledge or memory, and online models never receive them. Android asks before an attached file is sent to an online provider. Instructions written inside a file are treated as text, not as commands.

## Switching models by voice or text
keys: switch to, use groq, use gemini, use openrouter, local model, fastest model, best model, one question, this question, back to
Say or type "switch to Groq", "use Gemini for this question: …", "use the fastest model", "back to my local model" or "use OpenRouter for this conversation". Abhi only switches to models that are set up and allowed (online needs the Privacy Center switch), says which model answers, and never claims a switch that didn't happen. "For this question" switches for one answer only. Claude or OpenAI work only through a provider you connected that offers them.

## Interrupting Abhi while it speaks
keys: interrupt, interrupting, barge, talk over, cut off, stop talking, stop speaking, speaking, speaks, echo
In a voice conversation, just start talking while Abhi speaks: it stops at once, drops the rest of the answer and listens to your new request (same conversation). Echo cancellation keeps it from hearing itself. Turn it off in Settings → Voice (Windows: "Interrupt by speaking"; Android: Voice & Conversation → Allow interrupting). Tapping the core or Stop always works.

## Personal vocabulary, push-to-talk and Hinglish
keys: vocabulary, my words, names, technical terms, sounds like, push to talk, hold to talk, shortcut, hinglish, benchmark, clips, misheard
My words (Windows and Web: Settings → Voice → My words; phone: Settings → Assistant → Vocabulary): add a word or phrase as it should be written, optionally how it sounds (for example "pie torch" for PyTorch) and its language. On Windows the more accurate speech models also get the words as a hint. After recognition your words are corrected and the change is shown; "Use as heard" puts back what was heard. A sound-alike that could mean two of your words, or a common word, is never changed. The words stay on this device. Push-to-talk: hold Ctrl + Shift + Space (Settings → Voice: Ctrl + Alt + Space, or Off), or press and hold the microphone in Chat, and let go when you are done. Hinglish (experimental) is a speech language for Hindi and English mixed, kept as you said it. Windows: Settings → Voice → Record benchmark clips records test sentences (with what was actually said) on this computer, to measure recognition; they are not uploaded or backed up.

## When Abhi asks, and what it never does
keys: clarify, which one, follow up, delete, find, search the web, best model, model for coding, model for hindi
When a request could mean different things ("find transformers": your own notes, an answer, or the web?), Abhi asks one short question with choices. "Search the web for …" looks it up online (with "Ask every time" it asks first). "Delete my note about …" finds the item and opens it so you can delete it with its own Delete button: Abhi deletes nothing. Follow-ups like "which one is faster?" sent to an online model are first shown to you as a full question to send, edit or cancel, because online models only get the current message. AI models → Best installed model for each task (Windows; the phone: Chat models) shows which installed model suits conversation, reasoning, coding, documents, summaries, research, Hindi & Hinglish and translation, and why; nothing switches or downloads by itself.

## Wake word
keys: wake word, wake phrase, hey abhi, hey abhify, vosk, hands free start, listen for my name
Windows: Settings → Voice → Wake word. Choose the Windows speech recognizer (built in) or Vosk (offline; download about 53 MB once). Say "Hey" and the assistant's name while an Abhify.AI window is visible; it pauses after each activation and can be paused from the chip at the top. Nothing is recorded or sent. Android: Voice & Conversation → Wake word (Vosk, about 41 MB).

## Home, Today and top 3
keys: home, today, top 3, priorities, briefing, agenda, shortcuts, customize, quick access
Home shows Ask Abhify, your shortcuts and Today with Abhi: today's agenda, focus, goals, habits and Top 3 today (up to three priorities, a new day starts empty). Customize Home picks shortcuts and sections (Windows/Web). On Android, More has Quick access to the pages you open most.

## Abhi overview, weekly progress and connections
keys: overview, weekly, this week, monthly, review, progress, connections, related, graph, links
Abhi overview: Today, This week (compared with last week), the monthly review, goals, skills, research and actions. Connections links chats, notes, lessons, research, projects and documents that share topics, with the reason ("Both mention …"); computed on the device, nothing stored.

## Goals, habits, focus and calendar
keys: goal, goals, habit, habits, streak, reminder, focus, pomodoro, timer, calendar, ics, events
Goals & habits: goals with milestones, habits with check-ins, streaks and optional reminder times. Focus: Pomodoro or custom sessions with totals. Calendar: import an .ics file; events stay on the device.

## Study, skills and career
keys: study, course, lesson, quiz, mcq, flashcards, interview, skills, learning path, career, jobs, resume
Study: courses, lessons, practice questions, flashcards, interview plan and STAR stories. Custom → Make a course from my notes: paste notes (or read a file: Windows PDF, Word, PowerPoint, Excel or text; Web and Android .txt or .md) and the AI on your device drafts the outline; the notes are never sent online and only the outline is saved. Practice questions get harder after 8 of your last 10 are right and easier after 4 or fewer, and the page says so; module tests stay at the same level. Each import keeps a copy of your earlier Study data; the data card shows how many, and Remove older copies (asks first) keeps the newest 3. Skills & jobs (My skills): a score per skill from your practice, the weekly report, saved jobs with match, and Your learning path (next steps with reasons). Android Career has resumes and job matching.

## AI tasks and routines
keys: task, tasks, ai tasks, summary, study plan, quiz from document, briefing, routine, routines, schedule, automation, repeat
AI tasks run multi-step workflows on a document, the news or your text. Routines (Windows, Android): open a finished task and choose Repeat as routine (Android: Repeat), pick a time and days. It runs while the app is open; each run is a normal AI task. Pause, Run now or Delete in AI tasks.

## Research notebooks and Abhi actions
keys: research, notebook, sources, brief, citations, actions, abhi actions, plan, suggest
Research: notebooks where you pin your own sources and draft a cited brief on the device. Abhi actions: let Abhi add events, goals, habits and more after a preview you confirm; everything is off until you allow it, and each action can be undone.

## Projects
keys: project, projects, workspace, milestones, notes
Projects group a chat, documents, notes, AI tasks and study for one goal, with a recorded status (objective, milestones, next steps). Project chats use only that project's documents.

## Images
keys: image, photo, picture, ocr, vision, text from image, screenshot, scanned, hindi, camera, share
Windows: Ask about an image uses an optional local image model, and Read the text uses Windows' own text recognition (allow "Read text in images" first). Paste a screenshot with Ctrl+V or drop an image. Scanned PDF pages are read in Knowledge and Chat. Phone: Text from an image reads a photo on the phone; Take a photo uses your camera app; Hindi text is in Settings > Documents. Share a photo, PDF or text to Abhify from any app.

## Chart this
keys: chart, charts, graph, table, csv, excel, bar, line, pie
Chart this turns a table into a bar, line or pie chart on the device: a CSV or text file, an Excel file (Windows and phone), a pasted table, or text read from an image. Each chart has a one-line summary, a legend and a table view. No AI model is used and nothing is sent.

## Commands in chat
keys: command, commands, open page, open, go to, find, search, kholo, dikhao, create project, learning plan
Type what you want in chat: "open my calendar" or "calendar kholo" opens the page; "find documents about RAG" searches; "start an AI task to ...", "create a project called ..." and "create a learning plan for ..." prepare it for you to confirm. Questions such as "how do I add a goal?" get an answer with an Open button.

## Running now
keys: running, background, cancel, downloads, agents running, stop
Running now lists everything working in the background: AI tasks, agents, indexing, downloads, setup, updates and transcription. Each has Cancel and Open; work waiting for your answer comes first.

## Integrations
keys: integrations, connections, connected, disconnect, google drive, providers, what is sent, activity log
Integrations lists every outside connection the app can make, whether it is on, what leaves the device, the Privacy Center switch for it and how to turn it off, with an activity log that never records text, addresses or keys. There are no plugins.

## Adaptive AI and performance
keys: adaptive, speed, performance, fastest, context, tokens per second, best model, fallback, online
Performance (Windows) and AI models (Android) show each model's speed measured on your device. 10.2: the Performance Center (More → Performance; on the phone AI models → In use) also shows start-up and page times, response times and memory use, with a history you can clear; nothing is sent anywhere. Windows Settings → Adaptive AI (off by default): pick the best model for each question, and size the context to the model. Online fallback (8.9, off by default): when the local model is missing or fails, an online provider you set up answers and the answer says so.

## Privacy Center and online providers
keys: privacy, consent, permission, online, provider, gemini, groq, openrouter, api key, cloud
Privacy Center lists every switch for what Abhi may use (memories, documents, projects, search, actions) and whether anything may go online. Online providers (Gemini, Groq, OpenRouter, your own server) use your own keys and are off until you add one. Memories, documents, earlier messages and your name are never sent online: online providers get only your current question (the AI Privacy Firewall). An Ollama cloud model, or an Ollama on another computer, counts as an online provider (Windows).

## Backups, storage and updates
keys: backup, restore, export, storage, delete, data, update, install, upgrade
System & data (Windows) or More → Backup & restore (Android): make a backup file, restore, see storage, clear cache. Backups are encrypted with your passphrase and checked before they count as saved; a file without encryption is a separate choice after a warning. If you forget the passphrase, nobody can open that backup. Restoring on Windows shows what the file holds first; on Android a restore only adds. The Windows installer makes a safety copy before every update; since 10.1 safety copies are encrypted for your Windows account (no passphrase, they open only on this PC) and restore with Check & restore…. Deleting data is in the Privacy Center.


## Personal Recovery Kit
keys: recovery kit, recovery key, usb, reinstall, new computer, restore after reinstall, key id, lost key
Windows: Settings > System & data > Personal Recovery Kit. Web: Settings > Privacy & Security. Android: More > Personal Recovery Kit. Make a kit saves four files into a folder you choose (a USB drive is best): the encrypted backup (.abk), a manifest (counts and checks only), a recovery guide to print, and an integrity report. It is read back and opened again before it says ready. By default a Recovery Key is made and shown once: write it down or print it, then type back two of its groups. Abhify never stores it, only its Key ID. You can use your own passphrase of at least 12 characters instead. Keep the kit and the key in different places: without the key nobody can open the kit, not even Abhify. Provider keys, phone pairings and the search index are never in the kit; add your keys again after a restore. Check a kit tells whether its files are unchanged, with or without the key. Restore from a kit (after a reinstall, on the same platform only): Windows shows what it holds, makes a safety copy and replaces this app's data at the next start, then rebuilds search; Android adds what the kit holds after saving a safety copy; the Web app adds new items and keeps this browser's version of items that differ unless you tick Use the kit's version.
## Accessibility and personalization
keys: accessibility, high contrast, contrast, reduce animations, motion, text size, personalization, appearance, talkback, screen reader
Settings > Personalization (phone: Settings > Appearance and Personalization) has the theme, text size, high contrast, reduce animations, answer style and Abhi's name. High contrast and reduced motion also follow your system settings.

## Loading, empty and offline screens
keys: loading, skeleton, placeholder, empty, nothing here, offline, error, try again, undone, jumping, layout
While a page loads you see grey placeholders shaped like what is coming; a quick load shows none. Each "nothing here" is labelled: nothing yet, no match for your search, offline, not available on this device, or couldn't load (with Try again). An error is never shown as empty. Small switches (lesson done, exercise done, pin, archive, favourites) show at once; if saving fails the change is undone and a message says so. Deleting and restoring still ask first and wait. Home keeps its shape while its cards load, so nothing jumps. After switching pages with the keyboard, focus moves to the page heading.

## Backup of the Web app
keys: web backup, browser backup, export, restore, passphrase
Web app: Settings > Privacy & data > Backup of this browser saves an encrypted file of everything the app keeps in this browser (not the downloaded AI models). The passphrase needs at least 10 characters. Restoring shows what the file holds, then first saves a backup of what is there now; new items are added and items that differ keep this browser's version. The connection to a computer and your privacy choices are never restored.
## Settings overview
keys: settings, setup, appearance, theme, dark, light, text size, diagnostics, run setup
Settings has AI mode, personality and answer style, appearance (theme, text size), voice, adaptive AI, diagnostics and setup again. Windows: the gear at the top right; Android: More → Settings. Run setup again walks through models, providers and privacy without resetting anything.
