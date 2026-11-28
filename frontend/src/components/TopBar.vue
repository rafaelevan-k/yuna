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
    class="relative z-20 border-b transition-colors duration-300"
    :class="raised ? 'border-line bg-paper/85 backdrop-blur-md' : 'border-transparent bg-paper'"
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
      <div class="ml-auto flex items-center gap-1.5">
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
.icon-button {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  color: var(--muted);
  transition:
    color 0.2s,
    background-color 0.2s;
}
.icon-button:hover {
  color: var(--ink);
  background: color-mix(in oklab, var(--ink) 6%, transparent);
}
</style>
