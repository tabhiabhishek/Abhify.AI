Abhify.AI 8.2.0 standalone Web app

A static site: serve this folder over HTTPS (or http://localhost for testing), e.g. `python -m http.server 8080`.
It never contacts a backend: chats, memories, the assistant name and voice settings stay in this browser, and the AI runs in the
browser (WebLLM/WebGPU) after you approve a one-time model download inside the app. Browsers without WebGPU can't run the AI.
Study keeps its data in this browser only: use Study > Today > Export for a backup.
Voice input uses the browser's own speech recognition after a one-time notice (online, by the browser's maker). The wake phrase is not available in the browser.
