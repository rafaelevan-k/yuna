<script setup>
import { ArrowUp, FileText, Paperclip, Square, X } from "lucide-vue-next";
import { AnimatePresence, motion } from "motion-v";
import { nextTick, ref, watch } from "vue";

const props = defineProps({
  isStreaming: { type: Boolean, default: false },
  mode: { type: String, default: "chat" },
});
const emit = defineEmits(["send", "stop"]);

const text = ref("");
const file = ref(null);
const fileInput = ref(null);
const textarea = ref(null);

const MAX_HEIGHT = 200;
function autosize() {
  const el = textarea.value;
  if (!el) return;
  el.style.height = "auto";
  el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT)}px`;
}
watch(text, () => nextTick(autosize));

function onFileSelect(e) {
  file.value = e.target.files?.[0] ?? null;
  e.target.value = ""; // supaya file yang sama bisa dipilih lagi
  textarea.value?.focus();
}

function submit() {
  if (props.isStreaming || (!text.value.trim() && !file.value)) return;
  emit("send", text.value.trim(), file.value);
  text.value = "";
  file.value = null;
}

function onKeydown(e) {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    submit();
  }
}

const formatSize = (bytes) =>
  bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(0)} KB` : `${(bytes / 1048576).toFixed(1)} MB`;
defineExpose({ focus: () => textarea.value?.focus() });
</script>

<template>
  <form
    class="composer rounded-[22px] border border-line bg-surface p-2 shadow-[0_1px_2px_rgb(0_0_0/0.04),0_8px_24px_-12px_rgb(0_0_0/0.12)]"
    @submit.prevent="submit"
  >
    <AnimatePresence>
      <motion.div
        v-if="file"
        :initial="{ opacity: 0, height: 0 }"
        :animate="{ opacity: 1, height: 'auto' }"
        :exit="{ opacity: 0, height: 0 }"
        :transition="{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }"
        class="overflow-hidden"
      >
        <div class="mx-1 mt-1 mb-2 inline-flex max-w-full items-center gap-2.5 rounded-xl bg-paper py-2 pr-2 pl-3">
          <FileText :size="16" :stroke-width="1.75" class="accent-transition shrink-0 text-accent" />
          <span class="truncate text-[13.5px]">{{ file.name }}</span>
          <span class="shrink-0 text-[12px] text-muted">{{ formatSize(file.size) }}</span>
          <button
            type="button"
            class="grid h-6 w-6 shrink-0 place-items-center rounded-md text-muted hover:bg-line hover:text-ink"
            aria-label="Batalkan lampiran"
            @click="file = null"
          >
            <X :size="14" />
          </button>
        </div>
      </motion.div>
    </AnimatePresence>

    <div class="flex items-end gap-1.5">
      <button
        type="button"
        class="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-muted transition-colors hover:bg-paper hover:text-ink"
        aria-label="Lampirkan file"
        title="Lampirkan file (PDF, gambar, teks, kode, CSV, Excel)"
        @click="fileInput?.click()"
      >
        <Paperclip :size="19" :stroke-width="1.75" />
      </button>
      <input ref="fileInput" type="file" class="hidden" @change="onFileSelect" />

      <textarea
        ref="textarea"
        v-model="text"
        rows="1"
        :placeholder="mode === 'coding' ? 'Tanya soal kode…' : 'Tulis pesan untuk Yuna…'"
        aria-label="Pesan"
        class="thin-scroll max-h-[200px] min-h-10 flex-1 resize-none bg-transparent px-1 py-[9px] text-[15px] leading-[1.5] text-ink outline-none placeholder:text-muted/70"
        @keydown="onKeydown"
      />

      <motion.button
        v-if="isStreaming"
        key="stop"
        type="button"
        :initial="{ scale: 0.8, opacity: 0 }"
        :animate="{ scale: 1, opacity: 1 }"
        class="accent-transition grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-ink text-paper"
        aria-label="Hentikan jawaban"
        title="Hentikan jawaban"
        @click="emit('stop')"
      >
        <Square :size="14" :stroke-width="2.5" fill="currentColor" />
      </motion.button>
      <motion.button
        v-else
        key="send"
        type="submit"
        :initial="{ scale: 0.8, opacity: 0 }"
        :animate="{ scale: 1, opacity: 1 }"
        :while-press="{ scale: 0.92 }"
        :disabled="!text.trim() && !file"
        class="accent-transition grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-accent-ink disabled:bg-line disabled:text-muted"
        aria-label="Kirim"
      >
        <ArrowUp :size="19" :stroke-width="2.25" />
      </motion.button>
    </div>
  </form>
</template>

<style scoped>
/* Fokus: border sedikit lebih tegas + bayangan lebih dalam, tanpa garis berwarna */
.composer {
  transition:
    border-color 0.25s var(--ease-out),
    box-shadow 0.25s var(--ease-out);
}
.composer:focus-within {
  border-color: color-mix(in oklab, var(--ink) 22%, var(--line));
  box-shadow:
    0 1px 2px rgb(0 0 0 / 0.05),
    0 12px 32px -14px rgb(0 0 0 / 0.22);
}
:global(.dark) .composer:focus-within {
  box-shadow:
    0 1px 2px rgb(0 0 0 / 0.3),
    0 12px 32px -14px rgb(0 0 0 / 0.6);
}
</style>
