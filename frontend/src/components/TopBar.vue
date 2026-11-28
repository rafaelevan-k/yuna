<script setup>
import { Moon, Settings2, SquarePen, Sun } from "lucide-vue-next";
import ModeSwitch from "@/components/ModeSwitch.vue";
import { useTheme } from "@/composables/useTheme";

defineProps({
  model: { type: String, default: "" },
  raised: { type: Boolean, default: false },
});
const mode = defineModel("mode", { type: String, required: true });
const emit = defineEmits(["open-settings", "new-chat"]);

const { isDark, toggleTheme } = useTheme();
</script>

<template>
  <header
    class="relative z-20 border-b transition-colors duration-300"
    :class="raised ? 'border-line bg-paper/85 backdrop-blur-md' : 'border-transparent bg-paper'"
  >
    <div class="mx-auto flex h-16 max-w-[760px] items-center gap-3 px-4 sm:px-6">
      <div class="flex min-w-0 items-baseline gap-2.5">
        <span class="font-serif text-[26px] leading-none font-semibold tracking-[-0.02em]">Yuna</span>
        <span v-if="model" class="hidden truncate text-[12.5px] text-muted sm:inline" :title="`Model: ${model}`">
          {{ model }}
        </span>
      </div>

      <div class="ml-auto flex items-center gap-1.5">
        <ModeSwitch v-model="mode" />
        <span class="mx-1 h-5 w-px bg-line" aria-hidden="true" />
        <button class="icon-button" title="Chat baru" aria-label="Chat baru" @click="emit('new-chat')">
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
