<script setup>
import { Moon, PanelLeftOpen, Settings2, SquarePen, Sun } from "lucide-vue-next";
import ModeSwitch from "@/components/ModeSwitch.vue";
import { useTheme } from "@/composables/useTheme";

defineProps({
  raised: { type: Boolean, default: false },
  sidebarOpen: { type: Boolean, default: false },
});
const mode = defineModel("mode", { type: String, required: true });
const emit = defineEmits(["open-settings", "new-chat", "toggle-sidebar"]);

const { isDark, toggleTheme } = useTheme();
</script>

<template>
  <header
    class="relative z-20 transition-[background-color,box-shadow] duration-300"
    :class="raised ? 'bg-paper/80 shadow-[0_10px_24px_-18px_var(--clay-drop)] backdrop-blur-md' : 'bg-paper'"
  >
    <!-- Sidebar tersembunyi: tombol buka menempati posisi sidebar di pojok kiri jendela -->
    <button
      v-if="!sidebarOpen"
      class="icon-button absolute top-1/2 left-3 -translate-y-1/2"
      title="Tampilkan riwayat"
      aria-label="Tampilkan riwayat"
      @click="emit('toggle-sidebar')"
    >
      <PanelLeftOpen :size="18" :stroke-width="1.75" />
    </button>

    <div
      class="mx-auto flex h-16 max-w-[760px] items-center gap-3 pr-4 sm:pr-6"
      :class="sidebarOpen ? 'pl-4 sm:pl-6' : 'pl-14 sm:pl-16'"
    >
      <div class="ml-auto flex items-center gap-2">
        <ModeSwitch v-model="mode" />
        <span class="mx-1 h-5 w-px bg-line" aria-hidden="true" />
        <button
          v-if="!sidebarOpen"
          class="icon-button"
          title="Chat baru"
          aria-label="Chat baru"
          @click="emit('new-chat')"
        >
          <SquarePen :size="18" :stroke-width="1.75" />
        </button>
        <button class="icon-button" title="Pengaturan" aria-label="Pengaturan" @click="emit('open-settings')">
          <Settings2 :size="18" :stroke-width="1.75" />
        </button>
        <button
          class="icon-button"
          :title="isDark ? 'Mode terang' : 'Mode gelap'"
          :aria-label="isDark ? 'Mode terang' : 'Mode gelap'"
          @click="toggleTheme"
        >
          <Sun v-if="isDark" :size="18" :stroke-width="1.75" />
          <Moon v-else :size="18" :stroke-width="1.75" />
        </button>
      </div>
    </div>
  </header>
</template>

<style scoped>
/* Tombol ikon bulat bergaya clay */
.icon-button {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 999px;
  color: var(--muted);
  background: var(--surface);
  box-shadow:
    0 8px 16px -10px var(--clay-drop),
    inset 2px 2px 4px var(--clay-hi),
    inset -3px -3px 7px var(--clay-lo);
  transition:
    color 0.2s,
    transform 0.25s var(--ease-out),
    box-shadow 0.25s var(--ease-out);
}
.icon-button:hover {
  color: var(--ink);
  transform: translateY(-1px);
}
.icon-button:active {
  transform: translateY(1px);
  box-shadow:
    0 3px 6px -4px var(--clay-drop),
    inset 3px 3px 6px var(--clay-lo),
    inset -2px -2px 4px var(--clay-hi);
}
</style>
