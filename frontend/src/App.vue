<script setup>
import { nextTick, onMounted, ref, watch } from "vue";
import AppHeader from "@/components/AppHeader.vue";
import ChatComposer from "@/components/ChatComposer.vue";
import ChatMessage from "@/components/ChatMessage.vue";
import SettingsPanel from "@/components/SettingsPanel.vue";
import WelcomeScreen from "@/components/WelcomeScreen.vue";
import { useChat } from "@/composables/useChat";
import { useSettings } from "@/composables/useSettings";
import { useSpeech } from "@/composables/useSpeech";

const mode = ref("chat");
const { messages, isStreaming, send, retry, stop, newChat, loadHistory } = useChat(mode);
const { panelOpen, loadSettings, isProviderReady, modelFor, settings } = useSettings();
const { speakingId, error: speechError, speak } = useSpeech();

const chatModel = modelFor("chat");
const codingModel = modelFor("coding");

onMounted(async () => {
  loadHistory();
  const s = await loadSettings();
  // Provider mode chat belum siap (belum ada key) → langsung buka pengaturan
  if (s && !isProviderReady(s.chat.provider)) panelOpen.value = true;
});

// Auto-scroll ke pesan terbaru
const scroller = ref(null);
watch(
  messages,
  async () => {
    await nextTick();
    scroller.value?.scrollTo({ top: scroller.value.scrollHeight });
  },
  { deep: true },
);
</script>

<template>
  <div class="app-container h-screen">
    <!-- Lapisan dekorasi terpisah supaya tidak membuat container bisa di-scroll -->
    <div class="fixed inset-0 overflow-hidden pointer-events-none" aria-hidden="true">
      <div class="bg-glow bg-glow-1" />
      <div class="bg-glow bg-glow-2" />
    </div>

    <div class="max-w-4xl mx-auto p-4 md:p-6 flex flex-col h-screen relative z-10">
      <AppHeader
        v-model:mode="mode"
        :active-model="settings ? (mode === 'chat' ? chatModel : codingModel) : ''"
        @open-settings="panelOpen = true"
        @new-chat="newChat"
      />

      <main
        ref="scroller"
        class="flex-1 min-h-0 overflow-y-auto space-y-8 mb-6 px-2 py-4 chat-scroll-area"
        aria-live="polite"
      >
        <WelcomeScreen v-if="!messages.length" />
        <ChatMessage
          v-for="m in messages"
          :key="m.id"
          :message="m"
          :speaking="speakingId === m.id"
          @speak="speak(m.id, m.text)"
          @retry="retry(m.id)"
        />
      </main>

      <p v-if="speechError" class="text-xs text-red-500 mb-2 px-4">🔇 {{ speechError }}</p>
      <ChatComposer :is-streaming="isStreaming" @send="send" @stop="stop" />
    </div>

    <SettingsPanel v-model:open="panelOpen" />
  </div>
</template>
