<script setup>
import { computed } from "vue";
import { renderMarkdown } from "@/utils/markdown";

const props = defineProps({
  message: { type: Object, required: true },
  speaking: { type: Boolean, default: false },
});
const emit = defineEmits(["speak", "retry"]);

const isUser = computed(() => props.message.role === "user");
const html = computed(() => (isUser.value ? "" : renderMarkdown(props.message.text)));
</script>

<template>
  <div class="flex gap-4" :class="isUser ? 'justify-end' : 'justify-start'">
    <div v-if="!isUser" class="flex-shrink-0 mt-1">
      <div class="avatar-circle yuna-glow">
        <svg class="w-6 h-6 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"
          />
        </svg>
      </div>
    </div>

    <div class="max-w-[85%] sm:max-w-[75%] flex flex-col" :class="isUser ? 'items-end' : 'items-start'">
      <div class="flex items-center gap-2 mb-1.5 px-1 opacity-50 text-[10px] uppercase font-bold tracking-tighter">
        <span>{{ isUser ? "You" : "Yuna" }}</span>
        <span>•</span>
        <span>{{ message.time }}</span>
        <button
          v-if="message.failed && !message.streaming"
          class="ml-2 normal-case tracking-normal text-blue-500 hover:underline"
          @click="emit('retry')"
        >
          ↻ Coba lagi
        </button>
        <button
          v-else-if="!isUser && !message.streaming && message.text"
          class="ml-2 hover:text-blue-500 transition-colors"
          :title="speaking ? 'Hentikan suara' : 'Dengarkan suara'"
          :aria-label="speaking ? 'Hentikan suara' : 'Dengarkan suara'"
          @click="emit('speak')"
        >
          <svg v-if="!speaking" class="w-3 h-3" fill="currentColor" viewBox="0 0 24 24">
            <path
              d="M3 9v6h4l5 5V4L7 9H3zm13.5 3c0-1.77-1.02-3.29-2.5-4.03v8.05c1.48-.73 2.5-2.25 2.5-4.02zM14 3.23v2.06c2.89.86 5 3.54 5 6.71s-2.11 5.85-5 6.71v2.06c4.01-.91 7-4.49 7-8.77s-2.99-7.86-7-8.77z"
            />
          </svg>
          <svg v-else class="w-3 h-3" fill="currentColor" viewBox="0 0 24 24"><path d="M6 6h12v12H6z" /></svg>
        </button>
      </div>

      <div class="message-bubble px-5 py-3.5 rounded-3xl shadow-xl" :class="isUser ? 'user-bubble' : 'yuna-bubble'">
        <div v-if="message.streaming && !message.text" class="flex gap-2 py-2" aria-label="Yuna sedang mengetik">
          <span class="typing-dot" /><span class="typing-dot" /><span class="typing-dot" />
        </div>
        <!-- eslint-disable-next-line vue/no-v-html -- sudah disanitasi DOMPurify -->
        <div v-if="!isUser" class="yuna-content" v-html="html" />
        <div v-else class="user-content whitespace-pre-wrap text-sm leading-relaxed">{{ message.text }}</div>
      </div>
    </div>

    <div v-if="isUser" class="flex-shrink-0 mt-1">
      <div class="avatar-circle user-glow">
        <svg class="w-6 h-6 text-emerald-500" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"
          />
        </svg>
      </div>
    </div>
  </div>
</template>
