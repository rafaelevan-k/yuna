<script setup>
import { useTheme } from "@/composables/useTheme";

defineProps({ activeModel: { type: String, default: "" } });
const mode = defineModel("mode", { type: String, required: true });
const emit = defineEmits(["open-settings", "new-chat"]);

const { isDark, toggleTheme } = useTheme();
const MODES = [
  { id: "chat", label: "Chat" },
  { id: "coding", label: "Coding" },
];
</script>

<template>
  <header class="glass mb-6 p-4 rounded-2xl flex items-center justify-between shadow-2xl">
    <div class="flex items-center gap-3">
      <svg
        class="w-8 h-8 text-blue-600 dark:text-blue-400"
        fill="none"
        stroke="currentColor"
        viewBox="0 0 24 24"
        aria-hidden="true"
      >
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z" />
      </svg>
      <div>
        <h1 class="text-xl font-bold tracking-tight title-gradient">YUNA AI</h1>
        <p class="text-[10px] uppercase tracking-widest font-bold sub-title">{{ activeModel || "Future Assistant" }}</p>
      </div>
    </div>

    <div class="flex items-center gap-3">
      <div class="flex p-1 rounded-xl glass" role="tablist" aria-label="Mode">
        <button
          v-for="m in MODES"
          :key="m.id"
          role="tab"
          :aria-selected="mode === m.id"
          :class="{ active: mode === m.id }"
          class="mode-btn px-3 py-1 rounded-lg text-xs font-semibold transition-all"
          @click="mode = m.id"
        >
          {{ m.label }}
        </button>
      </div>

      <button
        class="icon-btn p-2 rounded-xl text-xl"
        title="Chat baru"
        aria-label="Chat baru"
        @click="emit('new-chat')"
      >
        ➕
      </button>
      <button
        class="icon-btn p-2 rounded-xl text-xl"
        title="Pengaturan"
        aria-label="Pengaturan"
        @click="emit('open-settings')"
      >
        ⚙️
      </button>
      <button
        class="icon-btn p-2 rounded-xl text-xl"
        :aria-label="isDark ? 'Mode terang' : 'Mode gelap'"
        @click="toggleTheme"
      >
        {{ isDark ? "☀️" : "🌙" }}
      </button>
    </div>
  </header>
</template>
