# Abhify.AI app guide

The built-in guide Abhi uses to answer questions about the app. One section per feature. "keys:" lists the words that
find a section. The same file is used on Windows, Web and Android.

## About Abhify.AI
keys: abhify, about abhify, version, private, offline, platforms, what can you do
Abhify.AI is a private personal AI that runs on your own device: a Windows app, an Android app and a Web app. They are separate: nothing syncs between them automatically. Abhi is the assistant's name (you can rename it). Chats, memories and documents stay on the device unless you allow an online provider in the Privacy Center.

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
Memory saves things you ask Abhi to remember and uses only the relevant ones in answers. Open Memory to see, edit, pin or delete them; a weekly review suggests what to keep. Turn memory off in Memory or Settings. Online providers get memories only if you allow it in the Privacy Center.

## Knowledge and documents
keys: knowledge, documents, document, pdf, files, folder, upload, search, semantic, rag, index
Windows: Knowledge watches a folder you choose and indexes PDFs and notes so chat can answer from them, with sources. Android: Knowledge has Documents (import PDFs, Word files or photos), Saved items and Projects; Knowledge Center has semantic search and corrections. Search by meaning needs the small embedding model.

## Transcribe audio or video
keys: transcribe, transcript, audio, video, recording, mp3, mp4, subtitles
Windows: Knowledge → Transcribe audio or video (or Ctrl+K). Uses the speech model on the computer; the file isn't kept. You get a transcript with timestamps: ask Abhi about it, copy, download or save it to Knowledge.

## Files in Chat
keys: attach, attachment, attached, paperclip, docx, xlsx, pptx, csv, excel, powerpoint, word file, spreadsheet, summarise file, summarize file
Attach files right in Chat: the paperclip button (Windows) or + (Android). PDF, Word (.docx), text, Markdown, CSV, Excel (.xlsx) and PowerPoint (.pptx); old .doc files aren't supported (save as .docx). Up to 5 files. Abhi reads them on your device, summarises them at once and answers follow-up questions with page, section, sheet or slide references. Windows keeps attached files for 24 hours or until you remove them or delete the chat; they are not added to Knowledge or memory, and online models never receive them. Android asks before an attached file is sent to an online provider. Instructions written inside a file are treated as text, not as commands.

## Switching models by voice or text
keys: switch to, use groq, use gemini, use openrouter, local model, fastest model, best model, one question, this question, back to
Say or type "switch to Groq", "use Gemini for this question: …", "use the fastest model", "back to my local model" or "use OpenRouter for this conversation". Abhi only switches to models that are set up and allowed (online needs the Privacy Center switch), says which model answers, and never claims a switch that didn't happen. "For this question" switches for one answer only. Claude or OpenAI work only through a provider you connected that offers them.

## Interrupting Abhi while it speaks
keys: interrupt, interrupting, barge, talk over, cut off, stop talking, stop speaking, speaking, speaks, echo
In a voice conversation, just start talking while Abhi speaks: it stops at once, drops the rest of the answer and listens to your new request (same conversation). Echo cancellation keeps it from hearing itself. Turn it off in Settings → Voice (Windows: "Interrupt by speaking"; Android: Voice & Conversation → Allow interrupting). Tapping the core or Stop always works.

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
Study: courses, lessons, practice questions, flashcards, interview plan and STAR stories. Skills & jobs (My skills): a score per skill from your practice, the weekly report, saved jobs with match, and Your learning path (next steps with reasons). Android Career has resumes and job matching.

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
keys: image, photo, picture, ocr, vision, text from image
Windows: Ask about an image uses an optional local image model (download it first). Android: Text from an image reads the text in a photo on the phone (ML Kit); Settings → Documents and text recognition controls it.

## Adaptive AI and performance
keys: adaptive, speed, performance, fastest, context, tokens per second, best model, fallback, online
Performance (Windows) and AI models (Android) show each model's speed measured on your device. Windows Settings → Adaptive AI (off by default): pick the best model for each question, and size the context to the model. Online fallback (8.9, off by default): when the local model is missing or fails, an online provider you set up answers and the answer says so.

## Privacy Center and online providers
keys: privacy, consent, permission, online, provider, gemini, groq, openrouter, api key, cloud
Privacy Center lists every switch for what Abhi may use (memories, documents, projects, search, actions) and whether anything may go online. Online providers (Gemini, Groq, OpenRouter, your own server) use your own keys and are off until you add one. Memories and documents are never sent online unless you allow it.

## Backups, storage and updates
keys: backup, restore, export, storage, delete, data, update, install, upgrade
System & data (Windows) or More → Backup & restore (Android): make a backup file, restore (adds only), see storage, clear cache. The Windows installer makes a backup before every update. Deleting data is in the Privacy Center.

## Settings overview
keys: settings, setup, appearance, theme, dark, light, text size, diagnostics, run setup
Settings has AI mode, personality and answer style, appearance (theme, text size), voice, adaptive AI, diagnostics and setup again. Windows: the gear at the top right; Android: More → Settings. Run setup again walks through models, providers and privacy without resetting anything.
