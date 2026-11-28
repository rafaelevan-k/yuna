<script setup>
import { ArrowDown } from "lucide-vue-next";
import { AnimatePresence, MotionConfig, motion } from "motion-v";
import { computed, nextTick, onMounted, ref, watch, watchEffect } from "vue";
import { getRagStatus } from "@/api/client";
import ChatComposer from "@/components/ChatComposer.vue";
import ChatMessage from "@/components/ChatMessage.vue";
import SettingsSheet from "@/components/SettingsSheet.vue";
import TopBar from "@/components/TopBar.vue";
import WelcomeScreen from "@/components/WelcomeScreen.vue";
import { useChat } from "@/composables/useChat";
import { useSettings } from "@/composables/useSettings";
import { useSmoothScroll } from "@/composables/useSmoothScroll";
import { useSpeech } from "@/composables/useSpeech";

const mode = ref(localStorage.getItem("yuna_mode") || "chat");
const { messages, isStreaming, send, retry, stop, newChat, loadHistory } = useChat(mode);
const { panelOpen, loadSettings, isProviderReady, settings } = useSettings();
const { speakingId, error: speechError, speak } = useSpeech();
const project = ref(null);

// Aksen (tosca / kunyit) mengikuti mode
watchEffect(() => {
  document.documentElement.dataset.mode = mode.value;
  localStorage.setItem("yuna_mode", mode.value);
});
const activeModel = computed(() => settings.value?.model?.model ?? "");

// ---------------------------------------------------------------- scroll
const scroller = ref(null);
const scrollContent = ref(null);
const { atBottom, scrolled, scrollToBottom, follow } = useSmoothScroll(scroller, scrollContent);

watch(messages, () => nextTick(follow), { deep: true });

async function onSend(text, file) {
  atBottom.value = true; // pesan baru: selalu ikut turun
  const pending = send(text, file);
  await nextTick();
  scrollToBottom();
  await pending;
}

function onNewChat() {
  newChat();
  speechError.value = "";
}

// ---------------------------------------------------------------- init
onMounted(async () => {
  await loadHistory();
  await nextTick();
  scrollToBottom({ immediate: true });

  const s = await loadSettings();
  if (s && !isProviderReady(s.model.provider)) panelOpen.value = true;
  project.value = await getRagStatus().catch(() => null);
});
</script>

<template>
  <MotionConfig reduced-motion="user">
    <div class="flex h-full flex-col">
      <TopBar
        v-model:mode="mode"
        :model="activeModel"
        :raised="scrolled"
        @open-settings="panelOpen = true"
        @new-chat="onNewChat"
      />

      <main ref="scroller" class="thin-scroll relative min-h-0 flex-1 overflow-y-auto" aria-live="polite">
        <div ref="scrollContent" class="mx-auto flex min-h-full max-w-[760px] flex-col px-4 sm:px-6">
          <WelcomeScreen
            v-if="!messages.length"
            :mode="mode"
            :project="project"
            @pick="(p) => onSend(p, null)"
            @open-settings="panelOpen = true"
          />
          <div v-else class="flex flex-col gap-7 pt-6 pb-10">
            <ChatMessage
              v-for="m in messages"
              :key="m.id"
              :message="m"
              :speaking="speakingId === m.id"
              @speak="speak(m.id, m.text)"
              @retry="retry(m.id)"
            />
          </div>
        </div>
      </main>

      <footer class="relative mx-auto w-full max-w-[760px] px-3 pb-3 sm:px-6 sm:pb-5">
        <!-- Pudar di atas composer supaya teks tidak terpotong tajam -->
        <div
          class="pointer-events-none absolute inset-x-0 -top-8 h-8 bg-gradient-to-t from-paper to-transparent"
          aria-hidden="true"
        />

        <AnimatePresence>
          <motion.button
            v-if="!atBottom && messages.length"
            key="to-bottom"
            class="absolute -top-12 left-1/2 flex items-center gap-1.5 rounded-full border border-line bg-surface px-3.5 py-1.5 text-[13px] text-muted shadow-sm hover:text-ink"
            :initial="{ opacity: 0, y: 8, x: '-50%' }"
            :animate="{ opacity: 1, y: 0, x: '-50%' }"
            :exit="{ opacity: 0, y: 8, x: '-50%' }"
            :transition="{ duration: 0.25 }"
            @click="scrollToBottom()"
          >
            <ArrowDown :size="14" /> Ke pesan terbaru
          </motion.button>
        </AnimatePresence>

        <p v-if="speechError" class="mb-2 px-2 text-[13px] text-danger" role="alert">
          Suara gagal diputar: {{ speechError }}
        </p>
        <ChatComposer :is-streaming="isStreaming" :mode="mode" @send="onSend" @stop="stop" />
      </footer>
    </div>

    <SettingsSheet v-model:open="panelOpen" @project-changed="(s) => (project = s)" />
  </MotionConfig>
</template>
