<script setup>
import { useMediaQuery } from "@vueuse/core";
import { ArrowDown } from "lucide-vue-next";
import { AnimatePresence, MotionConfig, motion } from "motion-v";
import { computed, nextTick, onMounted, ref, watch, watchEffect } from "vue";
import ChatComposer from "@/components/ChatComposer.vue";
import ChatMessage from "@/components/ChatMessage.vue";
import ComposerMeta from "@/components/ComposerMeta.vue";
import ProjectPicker from "@/components/ProjectPicker.vue";
import SessionSidebar from "@/components/SessionSidebar.vue";
import SettingsSheet from "@/components/SettingsSheet.vue";
import TopBar from "@/components/TopBar.vue";
import WelcomeScreen from "@/components/WelcomeScreen.vue";
import { useChat } from "@/composables/useChat";
import { useProfile } from "@/composables/useProfile";
import { useProject } from "@/composables/useProject";
import { useSessions } from "@/composables/useSessions";
import { useSettings } from "@/composables/useSettings";
import { useSmoothScroll } from "@/composables/useSmoothScroll";
import { useSpeech } from "@/composables/useSpeech";

const mode = ref(localStorage.getItem("yuna_mode") || "chat");
const {
  groups,
  loaded: sessionsLoaded,
  refresh: refreshSessions,
  refreshAfterReply,
  rename,
  remove,
} = useSessions(mode);
const {
  sessionId,
  messages,
  isStreaming,
  contextUsage,
  refreshContext,
  send,
  retry,
  stop,
  newChat,
  openSession,
  loadHistory,
} = useChat(mode, {
  onReplyDone: refreshAfterReply,
});
const { panelOpen, loadSettings, isProviderReady, settings } = useSettings();
const { preparingId, speakingId, error: speechError, speak } = useSpeech();
// Project (folder kode) per sesi coding
const projectCtl = useProject(sessionId, mode, messages);
const { project } = projectCtl;
const projectPicker = ref(null);

// Aksen (tosca / kunyit) mengikuti mode
watchEffect(() => {
  document.documentElement.dataset.mode = mode.value;
  localStorage.setItem("yuna_mode", mode.value);
});
const activeModel = computed(() => settings.value?.model?.model ?? "");
// Ganti model (batas konteks bisa berubah) → hitung ulang pemakaian konteks
watch(
  () => settings.value?.model,
  () => refreshContext(),
  { deep: true },
);

// ---------------------------------------------------------------- sidebar riwayat
// Desktop: panel tetap (bisa ditutup, diingat). Mobile: drawer, tertutup secara default.
const isDesktop = useMediaQuery("(min-width: 768px)");
const desktopSidebar = ref(localStorage.getItem("yuna_sidebar") !== "false");
const mobileSidebar = ref(false);
const sidebarOpen = computed(() => (isDesktop.value ? desktopSidebar.value : mobileSidebar.value));

function setSidebar(open) {
  if (isDesktop.value) {
    desktopSidebar.value = open;
    localStorage.setItem("yuna_sidebar", String(open));
  } else {
    mobileSidebar.value = open;
  }
}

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
  if (!isDesktop.value) mobileSidebar.value = false;
}

async function onSelectSession(id) {
  if (!isDesktop.value) mobileSidebar.value = false;
  await openSession(id);
  await nextTick();
  scrollToBottom({ immediate: true });
}

async function onDeleteSession(id) {
  await remove(id);
  if (id === sessionId.value) newChat();
}

// ---------------------------------------------------------------- init
const { loadProfile } = useProfile();

onMounted(async () => {
  loadProfile();
  refreshSessions();
  await loadHistory();
  await nextTick();
  scrollToBottom({ immediate: true });

  const s = await loadSettings();
  if (s && !isProviderReady(s.model.provider)) panelOpen.value = true;
});

const ease = [0.22, 1, 0.36, 1];
const sidebarProps = computed(() => ({
  groups: groups.value,
  activeId: sessionId.value,
  mode: mode.value,
  loaded: sessionsLoaded.value,
}));
</script>

<template>
  <MotionConfig reduced-motion="user">
    <div class="flex h-full">
      <!-- Riwayat: panel kiri di desktop -->
      <AnimatePresence :initial="false">
        <motion.aside
          v-if="isDesktop && sidebarOpen"
          key="sidebar"
          class="h-full shrink-0 overflow-hidden"
          :initial="{ width: 0, opacity: 0 }"
          :animate="{ width: 288, opacity: 1 }"
          :exit="{ width: 0, opacity: 0 }"
          :transition="{ duration: 0.35, ease }"
        >
          <div class="h-full w-[288px] py-3 pl-3">
            <div class="clay h-full overflow-hidden rounded-[28px]">
              <SessionSidebar
                v-bind="sidebarProps"
                @select="onSelectSession"
                @new-chat="onNewChat"
                @rename="rename"
                @delete="onDeleteSession"
                @close="setSidebar(false)"
              />
            </div>
          </div>
        </motion.aside>
      </AnimatePresence>

      <div class="flex h-full min-w-0 flex-1 flex-col">
        <TopBar
          v-model:mode="mode"
          :raised="scrolled"
          :sidebar-open="sidebarOpen"
          @open-settings="panelOpen = true"
          @new-chat="onNewChat"
          @toggle-sidebar="setSidebar(!sidebarOpen)"
        />

        <main ref="scroller" class="thin-scroll relative min-h-0 flex-1 overflow-y-auto" aria-live="polite">
          <div ref="scrollContent" class="mx-auto flex min-h-full max-w-[760px] flex-col px-4 sm:px-6">
            <WelcomeScreen
              v-if="!messages.length"
              :mode="mode"
              :project="project"
              @pick="(p) => onSend(p, null)"
              @choose-project="projectPicker?.show()"
            />
            <div v-else class="flex flex-col gap-7 pt-6 pb-10">
              <ChatMessage
                v-for="m in messages"
                :key="m.id"
                :message="m"
                :speaking="speakingId === m.id"
                :preparing="preparingId === m.id"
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
              class="clay-sm absolute -top-12 left-1/2 flex items-center gap-1.5 rounded-full px-4 py-2 text-[13px] text-muted hover:text-ink"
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
          <ComposerMeta :model="activeModel" :usage="contextUsage">
            <ProjectPicker
              v-if="mode === 'coding'"
              ref="projectPicker"
              :project="project"
              :recent="projectCtl.recent.value"
              :locked="projectCtl.locked.value"
              :choose="projectCtl.choose"
              :reindex="projectCtl.reindex"
              :refresh-recent="projectCtl.refreshRecent"
            />
          </ComposerMeta>
          <ChatComposer :is-streaming="isStreaming" :mode="mode" @send="onSend" @stop="stop" />
        </footer>
      </div>
    </div>

    <!-- Riwayat: drawer di mobile -->
    <AnimatePresence>
      <motion.div
        v-if="!isDesktop && sidebarOpen"
        key="drawer"
        class="fixed inset-0 z-40"
        :exit="{ opacity: 1, transition: { duration: 0.35 } }"
      >
        <motion.div
          class="absolute inset-0 bg-ink/25 backdrop-blur-[2px]"
          :initial="{ opacity: 0 }"
          :animate="{ opacity: 1 }"
          :exit="{ opacity: 0 }"
          @click="setSidebar(false)"
        />
        <motion.aside
          class="clay absolute inset-y-2 left-2 w-[84%] max-w-[320px] overflow-hidden rounded-[28px]"
          :initial="{ x: '-100%' }"
          :animate="{ x: 0 }"
          :exit="{ x: '-100%' }"
          :transition="{ duration: 0.35, ease }"
        >
          <SessionSidebar
            v-bind="sidebarProps"
            @select="onSelectSession"
            @new-chat="onNewChat"
            @rename="rename"
            @delete="onDeleteSession"
            @close="setSidebar(false)"
          />
        </motion.aside>
      </motion.div>
    </AnimatePresence>

    <SettingsSheet v-model:open="panelOpen" />
  </MotionConfig>
</template>
