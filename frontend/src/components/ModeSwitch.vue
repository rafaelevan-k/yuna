<script setup>
import { motion } from "motion-v";

const mode = defineModel({ type: String, required: true });

const MODES = [
  { id: "chat", label: "Chat" },
  { id: "coding", label: "Coding" },
];
</script>

<template>
  <div class="clay-press relative flex rounded-full p-1" role="radiogroup" aria-label="Mode Yuna">
    <button
      v-for="m in MODES"
      :key="m.id"
      role="radio"
      :aria-checked="mode === m.id"
      class="relative z-0 rounded-full px-4 py-1.5 text-[13px] font-medium transition-colors duration-300"
      :class="mode === m.id ? 'text-accent-ink' : 'text-muted hover:text-ink'"
      @click="mode = m.id"
    >
      <motion.span
        v-if="mode === m.id"
        layout-id="mode-pill"
        class="clay-accent absolute inset-0 -z-10 rounded-full"
        :transition="{ type: 'spring', stiffness: 420, damping: 34 }"
      />
      {{ m.label }}
    </button>
  </div>
</template>
