<script setup>
import { ref, computed, onMounted, watch, nextTick } from "vue";
import { marked } from "marked";
import DOMPurify from "dompurify";
import { API_BASE, getSettings } from "./api.js";
import SettingsPanel from "./components/SettingsPanel.vue";

/* ================= SETTINGS (provider / model / API key) ================= */
const settingsOpen = ref(false);
const settings = ref(null);
const activeModel = computed(() => settings.value?.[mode.value]?.model || "");

async function loadSettings() {
  try {
    settings.value = await getSettings();
    // Provider mode chat belum punya API key → langsung buka pengaturan
    const p = settings.value.providers[settings.value.chat.provider];
    if (p?.needs_key && !p.key_configured) settingsOpen.value = true;
  } catch (err) {
    console.warn("Backend belum bisa dihubungi", err);
  }
}
onMounted(loadSettings);

const message = ref("");
const mode = ref("chat");
const messages = ref([]);
const isDark = ref(false);
const chatContainer = ref(null);

// NEW: File selection state
const selectedFile = ref(null);

/* ================= SESSION ================= */
function getSessionId() {
  let id = localStorage.getItem("yuna_session_id");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("yuna_session_id", id);
  }
  return id;
}
const sessionId = getSessionId();

/* ================= DARK MODE ================= */
onMounted(() => {
  isDark.value = localStorage.getItem("yuna_dark") !== "false";
  document.documentElement.classList.toggle("dark", isDark.value);
});

function toggleDark() {
  isDark.value = !isDark.value;
  localStorage.setItem("yuna_dark", isDark.value);
  document.documentElement.classList.toggle("dark", isDark.value);
}

/* ================= AUTO SCROLL ================= */
watch(
  messages,
  async () => {
    await nextTick();
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight;
    }
  },
  { deep: true },
);

/* ================= SEND MESSAGE ================= */
async function sendMessage() {
  if (!message.value && !selectedFile.value) return;

  // 1. If there's a file, upload it first
  if (selectedFile.value) {
    const uploaded = await uploadFile(selectedFile.value);
    const time = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    selectedFile.value = null; // Clear after upload

    if (!uploaded?.filename) {
      messages.value.push({
        role: "yuna",
        text: `⚠️ Upload gagal: ${uploaded?.detail || "server tidak merespons"}`,
        time,
      });
      return;
    }

    messages.value.push({ role: "user", text: `📎 Uploaded: ${uploaded.filename}`, time });

    // If user didn't type anything, automatically ask to explain the file
    if (!message.value) {
      message.value = `Jelaskan isi file ${uploaded.filename}`;
    }
  }

  // 2. Send the message
  const userText = message.value;
  messages.value.push({
    role: "user",
    text: userText,
    time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
  });

  const yunaIndex = messages.value.length;
  messages.value.push({
    role: "yuna",
    text: "",
    streaming: true,
    time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
  });

  message.value = "";

  try {
    await streamChat(
      { message: userText, mode: mode.value, session_id: sessionId },
      (chunk) => { messages.value[yunaIndex].text += chunk; },
    );
  } catch (err) {
    console.error("Chat stream failed", err);
    messages.value[yunaIndex].text += `\n\n⚠️ ${err.message || "Koneksi ke Yuna terputus."}`;
  } finally {
    messages.value[yunaIndex].streaming = false;
  }
}

/**
 * POST + baca Server-Sent Events secara manual.
 * (EventSource hanya bisa GET, dan GET ke localhost bisa dipicu situs lain.)
 */
async function streamChat(body, onChunk) {
  const res = await fetch(`${API_BASE}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok || !res.body) {
    throw new Error(`Server error ${res.status}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sep;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const rawEvent = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);

      let eventName = "message";
      const dataLines = [];
      for (const line of rawEvent.split("\n")) {
        if (line.startsWith(":")) continue; // komentar / handshake
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) {
          const v = line.slice(5);
          dataLines.push(v.startsWith(" ") ? v.slice(1) : v);
        }
      }
      if (eventName === "end") return;
      const data = dataLines.join("\n");
      if (dataLines.length && data !== "[DONE]") onChunk(data);
    }
  }
}

function renderMarkdown(text) {
  return DOMPurify.sanitize(marked.parse(text || ""));
}

/* ================= UPLOAD HANDLER ================= */
async function uploadFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  try {
    const res = await fetch(`${API_BASE}/upload`, {
      method: "POST",
      body: formData,
    });
    return await res.json(); // { filename } atau { detail } saat error
  } catch (err) {
    console.error("Upload failed", err);
    return null;
  }
}

function handleFileSelect(e) {
  const file = e.target.files[0];
  if (file) {
    selectedFile.value = file;
  }
}

function cancelFile() {
  selectedFile.value = null;
}

/* ================= TTS ================= */
const isSpeaking = ref(false);
async function playSpeech(text) {
  if (isSpeaking.value) return;
  isSpeaking.value = true;
  
  try {
    const res = await fetch(`${API_BASE}/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: text.replace(/[#*`]/g, "") }) // Clean markdown for TTS
    });
    const data = await res.json();
    if (data.audio_url) {
      const audio = new Audio(data.audio_url);
      audio.play();
      audio.onended = () => { isSpeaking.value = false; };
    }
  } catch (err) {
    console.error("TTS failed", err);
    isSpeaking.value = false;
  }
}
</script>

<template>
  <div class="app-container min-h-screen transition-all duration-500">
    <div class="bg-glow bg-glow-1"></div>
    <div class="bg-glow bg-glow-2"></div>
    
    <div class="main-layout max-w-4xl mx-auto p-4 md:p-6 flex flex-col h-screen relative z-10">
      <!-- HEADER -->
      <header class="glass-header mb-6 p-4 rounded-2xl flex items-center justify-between shadow-2xl">
        <div class="flex items-center gap-3">
          <div class="brand-logo-container">
            <svg class="w-8 h-8 text-blue-600 dark:text-blue-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
            </svg>
          </div>
          <div>
            <h1 class="text-xl font-bold tracking-tight title-gradient">YUNA AI</h1>
            <p class="text-[10px] uppercase tracking-widest font-bold sub-title">
              {{ activeModel || "Future Assistant" }}
            </p>
          </div>
        </div>

        <div class="flex items-center gap-3">
          <div class="mode-selector flex p-1 rounded-xl glass-border">
            <button @click="mode = 'chat'" :class="{ 'active': mode === 'chat' }" class="mode-btn px-3 py-1 rounded-lg text-xs font-semibold transition-all">Chat</button>
            <button @click="mode = 'coding'" :class="{ 'active': mode === 'coding' }" class="mode-btn px-3 py-1 rounded-lg text-xs font-semibold transition-all">Coding</button>
          </div>

          <button @click="settingsOpen = true" class="theme-toggle-btn p-2 rounded-xl transition-all text-xl" title="Pengaturan model & API key" aria-label="Pengaturan">
            ⚙️
          </button>

          <button @click="toggleDark" class="theme-toggle-btn p-2 rounded-xl transition-all text-xl">
            <span v-if="isDark">☀️</span>
            <span v-else>🌙</span>
          </button>
        </div>
      </header>

      <!-- CHAT AREA -->
      <div ref="chatContainer" class="flex-1 overflow-y-auto space-y-8 mb-6 px-2 py-4 chat-scroll-area">
        <div v-if="messages.length === 0" class="welcome-screen flex flex-col items-center justify-center h-full opacity-40 text-center space-y-6">
          <svg class="w-20 h-20 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
          </svg>
          <p class="text-xl font-bold welcome-text">Halo! Aku Yuna. Ada yang bisa aku bantu?</p>
        </div>

        <div v-for="(m, i) in messages" :key="i" class="message-wrapper flex gap-4" :class="m.role === 'user' ? 'justify-end' : 'justify-start'">
          <div v-if="m.role === 'yuna'" class="avatar-container flex-shrink-0 mt-1">
            <div class="avatar-circle yuna-glow">
              <svg class="w-6 h-6 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
              </svg>
            </div>
          </div>

          <div class="max-w-[85%] sm:max-w-[75%] flex flex-col" :class="m.role === 'user' ? 'items-end' : 'items-start'">
            <div class="flex items-center gap-2 mb-1.5 px-1 opacity-50 text-[10px] uppercase font-bold tracking-tighter dark:text-white text-gray-900">
              <span>{{ m.role === "user" ? "You" : "Yuna" }}</span>
              <span>•</span>
              <span>{{ m.time }}</span>
              <button v-if="m.role === 'yuna' && !m.streaming" @click="playSpeech(m.text)" class="ml-2 hover:text-blue-500 transition-colors" title="Dengarkan Suara">
                <svg class="w-3 h-3" fill="currentColor" viewBox="0 0 24 24"><path d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z"/></svg>
              </button>
            </div>

            <div class="message-bubble px-5 py-3.5 rounded-3xl relative shadow-xl" :class="m.role === 'user' ? 'user-bubble' : 'yuna-bubble'">
              <div v-if="m.streaming && m.text === ''" class="flex gap-2 py-2">
                <span class="typing-dot"></span><span class="typing-dot"></span><span class="typing-dot"></span>
              </div>
              <div v-if="m.role === 'yuna'" v-html="renderMarkdown(m.text)" class="prose prose-sm yuna-content" />
              <div v-else class="user-content whitespace-pre-wrap text-sm leading-relaxed">
                {{ m.text }}
              </div>
            </div>
          </div>

          <div v-if="m.role === 'user'" class="avatar-container flex-shrink-0 mt-1">
            <div class="avatar-circle user-glow">
              <svg class="w-6 h-6 text-emerald-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
              </svg>
            </div>
          </div>
        </div>
      </div>

      <!-- FILE PREVIEW -->
      <div v-if="selectedFile" class="file-preview-bar mx-4 mb-2 p-3 rounded-2xl flex items-center justify-between animate-slide-in">
        <div class="flex items-center gap-3">
          <div class="file-icon">📄</div>
          <div class="flex flex-col">
            <span class="text-xs font-bold">{{ selectedFile.name }}</span>
            <span class="text-[10px] opacity-50">{{ selectedFile.type || 'Unknown' }} • {{ (selectedFile.size / 1024).toFixed(1) }} KB</span>
          </div>
        </div>
        <button @click="cancelFile" class="text-xs text-red-500 hover:underline">Batal</button>
      </div>

      <!-- INPUT AREA -->
      <footer class="input-container relative p-2 rounded-3xl border shadow-2xl">
        <div class="flex items-center gap-2 p-1">
          <label class="flex-shrink-0 cursor-pointer">
            <input type="file" @change="handleFileSelect" class="hidden" />
            <div class="upload-icon-btn p-3 rounded-2xl transition-all">
              <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13" />
              </svg>
            </div>
          </label>
          <input v-model="message" @keyup.enter="sendMessage" placeholder="Tanya Yuna sesuatu..." class="chat-input flex-1 bg-transparent px-4 py-3 text-sm focus:outline-none" />
          <button @click="sendMessage" class="send-btn p-3 rounded-2xl shadow-lg transition-all active:scale-95">
            <svg class="w-6 h-6 fill-current" viewBox="0 0 24 24"><path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" /></svg>
          </button>
        </div>
      </footer>
    </div>

    <SettingsPanel :open="settingsOpen" @close="settingsOpen = false" @saved="(s) => (settings = s)" />
  </div>
</template>

<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;600;800&family=JetBrains+Mono&display=swap');

:root {
  --bg-color: #ffffff;
  --text-main: #1a1a1a;
  --text-sub: #64748b;
  --glass-bg: rgba(255, 255, 255, 0.8);
  --glass-border: rgba(0, 0, 0, 0.08);
  --yuna-bubble-bg: #f1f5f9;
  --user-bubble-bg: #2563eb;
  --user-text: #ffffff;
  --yuna-text: #1e293b;
}

.dark {
  --bg-color: #0a0a0f;
  --text-main: #f8fafc;
  --text-sub: #94a3b8;
  --glass-bg: rgba(255, 255, 255, 0.03);
  --glass-border: rgba(255, 255, 255, 0.1);
  --yuna-bubble-bg: rgba(255, 255, 255, 0.05);
  --user-bubble-bg: #2563eb;
  --user-text: #ffffff;
  --yuna-text: #f1f5f9;
}

body {
  margin: 0; padding: 0;
  font-family: 'Plus Jakarta Sans', sans-serif;
  background-color: var(--bg-color);
  color: var(--text-main);
  transition: all 0.5s ease;
}

.app-container { background-color: var(--bg-color); position: relative; overflow: hidden; }
.dark .app-container { background: radial-gradient(circle at top right, #1a1a2e 0%, #0a0a0f 100%); }

.bg-glow { position: absolute; width: 60vw; height: 60vw; border-radius: 50%; filter: blur(100px); z-index: 1; opacity: 0.1; pointer-events: none; }
.bg-glow-1 { background: #3b82f6; top: -15%; right: -10%; }
.bg-glow-2 { background: #8b5cf6; bottom: -15%; left: -10%; }

.glass-header, .input-container {
  background: var(--glass-bg);
  backdrop-filter: blur(20px);
  border: 1px solid var(--glass-border);
}

.title-gradient { background: linear-gradient(to right, #2563eb, #9333ea); -webkit-background-clip: text; background-clip: text; -webkit-text-fill-color: transparent; display: inline-block; }
.sub-title { color: #64748b; }
.dark .sub-title { color: #94a3b8; }

.mode-btn { color: #64748b; }
.dark .mode-btn { color: rgba(255, 255, 255, 0.4); }
.mode-btn.active { background: #2563eb; color: white; box-shadow: 0 4px 12px rgba(37, 99, 235, 0.3); }

.theme-toggle-btn { background: rgba(0, 0, 0, 0.05); border: 1px solid var(--glass-border); }
.dark .theme-toggle-btn { background: rgba(255, 255, 255, 0.05); }

.welcome-text { color: var(--text-main); }
.message-info { color: var(--text-sub); font-size: 10px; font-weight: bold; text-transform: uppercase; }

.message-bubble { border: 1px solid var(--glass-border); animation: messageSlide 0.4s ease-out both; }
@keyframes messageSlide { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }

.yuna-bubble { background: var(--yuna-bubble-bg); border-bottom-left-radius: 4px; }
.user-bubble { background: var(--user-bubble-bg); border-bottom-right-radius: 4px; border: none; }

.yuna-content { color: var(--yuna-text) !important; }
.dark .yuna-content { color: #f1f5f9 !important; }
.yuna-content * { color: inherit !important; }

.user-content { color: var(--user-text); font-medium: true; }

.avatar-circle { width: 42px; height: 42px; border-radius: 16px; display: flex; align-items: center; justify-content: center; background: var(--glass-bg); border: 1px solid var(--glass-border); }
.user-glow { box-shadow: 0 4px 15px rgba(16, 185, 129, 0.1); }
.yuna-glow { box-shadow: 0 4px 15px rgba(37, 99, 235, 0.1); }

/* THEMED SCROLLBAR */
.chat-scroll-area::-webkit-scrollbar {
  width: 5px;
}
.chat-scroll-area::-webkit-scrollbar-track {
  background: transparent;
}
.chat-scroll-area::-webkit-scrollbar-thumb {
  background: rgba(0, 0, 0, 0.1);
  border-radius: 10px;
}
.dark .chat-scroll-area::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.1);
}
.chat-scroll-area::-webkit-scrollbar-thumb:hover {
  background: #2563eb;
}

.chat-input { color: var(--text-main); }
.chat-input::placeholder { color: var(--text-sub); opacity: 0.5; }

.upload-icon-btn { color: var(--text-sub); background: rgba(0,0,0,0.03); }
.dark .upload-icon-btn { background: rgba(255,255,255,0.03); }

.send-btn { background: linear-gradient(135deg, #2563eb, #4f46e5); color: white; }

.typing-dot { width: 5px; height: 5px; background: #3b82f6; border-radius: 50%; animation: typingPulse 1.4s infinite both; }
@keyframes typingPulse { 0%, 80%, 100% { transform: scale(0.7); opacity: 0.3; } 40% { transform: scale(1.2); opacity: 1; } }

.prose pre { background: rgba(0, 0, 0, 0.05) !important; padding: 12px !important; border-radius: 12px; }
.dark .prose pre { background: rgba(0, 0, 0, 0.4) !important; }

/* FILE PREVIEW STYLES */
.file-preview-bar {
  background: var(--glass-bg);
  border: 1px solid var(--accent-blue);
  backdrop-filter: blur(10px);
}
@keyframes slideIn { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
.animate-slide-in { animation: slideIn 0.3s ease-out; }
</style>
