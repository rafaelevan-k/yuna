<script setup>
import { ref } from "vue";

defineProps({ isStreaming: { type: Boolean, default: false } });
const emit = defineEmits(["send", "stop"]);

const text = ref("");
const file = ref(null);
const fileInput = ref(null);

function onFileSelect(e) {
  file.value = e.target.files?.[0] ?? null;
  e.target.value = ""; // supaya file yang sama bisa dipilih lagi
}

function submit() {
  if (!text.value.trim() && !file.value) return;
  emit("send", text.value, file.value);
  text.value = "";
  file.value = null;
}
</script>

<template>
  <div>
    <div v-if="file" class="file-preview-bar mx-4 mb-2 p-3 rounded-2xl flex items-center justify-between">
      <div class="flex items-center gap-3">
        <span aria-hidden="true">📄</span>
        <div class="flex flex-col">
          <span class="text-xs font-bold">{{ file.name }}</span>
          <span class="text-[10px] opacity-50"
            >{{ file.type || "Unknown" }} • {{ (file.size / 1024).toFixed(1) }} KB</span
          >
        </div>
      </div>
      <button class="text-xs text-red-500 hover:underline" @click="file = null">Batal</button>
    </div>

    <footer class="glass relative p-2 rounded-3xl shadow-2xl">
      <form class="flex items-center gap-2 p-1" @submit.prevent="submit">
        <button
          type="button"
          class="upload-icon-btn p-3 rounded-2xl"
          aria-label="Lampirkan file"
          @click="fileInput?.click()"
        >
          <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13"
            />
          </svg>
        </button>
        <input ref="fileInput" type="file" class="hidden" @change="onFileSelect" />

        <input
          v-model="text"
          placeholder="Tanya Yuna sesuatu..."
          aria-label="Pesan"
          class="chat-input flex-1 bg-transparent px-4 py-3 text-sm focus:outline-none"
        />

        <button
          v-if="isStreaming"
          type="button"
          class="primary-btn p-3 rounded-2xl shadow-lg active:scale-95"
          aria-label="Hentikan jawaban"
          title="Hentikan jawaban"
          @click="emit('stop')"
        >
          <svg class="w-6 h-6 fill-current" viewBox="0 0 24 24"><path d="M6 6h12v12H6z" /></svg>
        </button>
        <button v-else type="submit" class="primary-btn p-3 rounded-2xl shadow-lg active:scale-95" aria-label="Kirim">
          <svg class="w-6 h-6 fill-current" viewBox="0 0 24 24"><path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" /></svg>
        </button>
      </form>
    </footer>
  </div>
</template>
