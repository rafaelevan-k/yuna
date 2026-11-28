<script setup>
import { motion } from "motion-v";

const mode = defineModel({ type: String, required: true });

const MODES = [
  { id: "chat", label: "Chat" },
  { id: "coding", label: "Coding" },
];
</script>

<template>
  <div class="relative flex rounded-full border border-line bg-surface p-0.5" role="radiogroup" aria-label="Mode Yuna">
    <button
      v-for="m in MODES"
      :key="m.id"
      role="radio"
      :aria-checked="mode === m.id"
      class="relative z-0 rounded-full px-3.5 py-1 text-[13px] font-medium transition-colors duration-300"
      :class="mode === m.id ? 'text-accent-ink' : 'text-muted hover:text-ink'"
      @click="mode = m.id"
    >
      <motion.span
        v-if="mode === m.id"
        layout-id="mode-pill"
        class="accent-transition absolute inset-0 -z-10 rounded-full bg-accent"
        :transition="{ type: 'spring', stiffness: 420, damping: 34 }"
      />
      {{ m.label }}
    </button>
  </div>
</template>
