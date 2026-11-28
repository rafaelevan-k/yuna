<script setup>
import { Check, Copy, LoaderCircle, RotateCw, Square, Volume2 } from "lucide-vue-next";
import { motion } from "motion-v";
import { computed, ref } from "vue";
import { renderMarkdown } from "@/utils/markdown";

const props = defineProps({
  message: { type: Object, required: true },
  speaking: { type: Boolean, default: false },
  preparing: { type: Boolean, default: false }, // suara sedang disiapkan
});
const emit = defineEmits(["speak", "retry"]);

const isUser = computed(() => props.message.role === "user");
const html = computed(() => (isUser.value ? "" : renderMarkdown(props.message.text)));
const isUpload = computed(() => isUser.value && props.message.text.startsWith("📎 "));

const copied = ref(false);
async function copy() {
  await navigator.clipboard.writeText(props.message.text);
  copied.value = true;
  setTimeout(() => (copied.value = false), 1500);
}

const enter = computed(() =>
  props.message.restored ? false : { opacity: 0, y: isUser.value ? 10 : 6, scale: isUser.value ? 0.98 : 1 },
);
</script>

<template>
  <motion.article
    :initial="enter"
    :animate="{ opacity: 1, y: 0, scale: 1 }"
    :transition="{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }"
    class="group"
    :class="isUser ? 'flex justify-end' : ''"
    :title="message.time"
    :aria-label="isUser ? 'Pesan kamu' : 'Jawaban Yuna'"
  >
    <!-- Pesan Revs -->
    <div
      v-if="isUser"
      class="clay-sm max-w-[85%] rounded-[24px] rounded-br-lg bg-accent-soft px-5 py-3 text-[15px] leading-relaxed whitespace-pre-wrap"
      :class="isUpload ? 'text-muted' : 'text-ink'"
    >
      {{ isUpload ? message.text.slice(2).trim() : message.text }}
    </div>

    <!-- Jawaban Yuna -->
    <div v-else class="max-w-[68ch]">
      <div
        v-if="message.streaming && !message.text"
        class="reply text-muted italic"
        role="status"
        aria-label="Yuna sedang menulis"
      >
        <span class="writing-caret">Sebentar</span>
      </div>
      <!-- eslint-disable vue/no-v-html -- html sudah disanitasi DOMPurify (utils/markdown) -->
      <div
        v-else
        class="reply"
        :class="[{ 'writing-caret': message.streaming }, message.failed && 'text-muted']"
        v-html="html"
      />
      <!-- eslint-enable vue/no-v-html -->

      <div
        v-if="!message.streaming && message.text"
        class="mt-2.5 -ml-2 flex items-center gap-1 transition-opacity duration-200"
        :class="
          message.failed || speaking || preparing
            ? ''
            : 'sm:opacity-0 sm:group-hover:opacity-100 sm:focus-within:opacity-100'
        "
      >
        <button v-if="message.failed" class="action accent-transition text-accent" @click="emit('retry')">
          <RotateCw :size="15" :stroke-width="1.75" /> <span>Coba lagi</span>
        </button>
        <template v-else>
          <button class="action" :aria-label="copied ? 'Tersalin' : 'Salin jawaban'" @click="copy">
            <Check v-if="copied" :size="15" :stroke-width="1.75" />
            <Copy v-else :size="15" :stroke-width="1.75" />
            <span>{{ copied ? "Tersalin" : "Salin" }}</span>
          </button>
          <button
            class="action"
            :class="{ 'is-active': speaking || preparing }"
            :aria-label="preparing ? 'Batalkan suara' : speaking ? 'Hentikan suara' : 'Dengarkan'"
            :aria-busy="preparing"
            @click="emit('speak')"
          >
            <LoaderCircle v-if="preparing" :size="15" :stroke-width="2" class="animate-spin" />
            <Square v-else-if="speaking" :size="13" :stroke-width="2" />
            <Volume2 v-else :size="15" :stroke-width="1.75" />
            <span v-if="preparing">Menyiapkan suara… <span class="opacity-60">(klik untuk batal)</span></span>
            <span v-else>{{ speaking ? "Berhenti" : "Dengarkan" }}</span>
          </button>
        </template>
      </div>
    </div>
  </motion.article>
</template>

<style scoped>
/* Aksi kecil: pil clay yang muncul saat hover */
.action {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 11px;
  border-radius: 999px;
  font-size: 12.5px;
  color: var(--muted);
  transition:
    color 0.2s,
    background-color 0.2s,
    box-shadow 0.25s var(--ease-out);
}
.action:hover,
.action.is-active {
  color: var(--ink);
  background: var(--surface);
  box-shadow:
    0 6px 12px -8px var(--clay-drop),
    inset 2px 2px 4px var(--clay-hi),
    inset -2px -2px 5px var(--clay-lo);
}
</style>
