<script setup>
import { onClickOutside } from "@vueuse/core";
import { AnimatePresence, motion } from "motion-v";
import { computed, ref } from "vue";

const props = defineProps({
  model: { type: String, default: "" },
  usage: { type: Object, default: null }, // { used, limit, estimated }
});

const full = new Intl.NumberFormat("id-ID");

const ratio = computed(() => (props.usage?.limit ? Math.min(1, props.usage.used / props.usage.limit) : 0));
const level = computed(() => (ratio.value >= 0.9 ? "full" : ratio.value >= 0.7 ? "high" : "ok"));
const color = computed(() =>
  level.value === "full" ? "var(--danger)" : level.value === "high" ? "var(--kunyit)" : "var(--accent)",
);
const percent = computed(() =>
  new Intl.NumberFormat("id-ID", { maximumFractionDigits: ratio.value < 0.01 ? 2 : 1 }).format(ratio.value * 100),
);

// Lingkaran progres kecil
const R = 6;
const CIRC = 2 * Math.PI * R;
const dash = computed(() => `${Math.max(ratio.value * CIRC, ratio.value > 0 ? 1.5 : 0)} ${CIRC}`);

// Card rincian: hover / fokus keyboard / ketuk (layar sentuh)
const open = ref(false);
const pinned = ref(false);
const root = ref(null);
onClickOutside(root, () => {
  pinned.value = false;
  open.value = false;
});
const show = () => (open.value = true);
const hide = () => {
  if (!pinned.value) open.value = false;
};
function toggle() {
  pinned.value = !pinned.value;
  open.value = pinned.value;
}
function close() {
  pinned.value = false;
  open.value = false;
}
</script>

<template>
  <div v-if="model || usage || $slots.default" class="mb-2 flex items-center gap-2.5 px-2 text-[12.5px] text-muted">
    <!-- Kiri: mis. pemilih project di mode coding -->
    <div class="mr-auto min-w-0"><slot /></div>
    <span v-if="model" class="truncate" :title="`Model: ${model}`">{{ model }}</span>

    <div v-if="usage" ref="root" class="relative" @mouseenter="show" @mouseleave="hide">
      <button
        type="button"
        class="clay-sm grid h-7 w-7 place-items-center rounded-full"
        :aria-expanded="open"
        aria-controls="context-card"
        :aria-label="`Pemakaian konteks ${percent}%`"
        @focus="show"
        @blur="hide"
        @click="toggle"
        @keydown.esc="close"
      >
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" class="-rotate-90">
          <circle cx="8" cy="8" :r="R" fill="none" stroke="var(--line)" stroke-width="2.5" />
          <circle
            cx="8"
            cy="8"
            :r="R"
            fill="none"
            stroke-width="2.5"
            stroke-linecap="round"
            :stroke="color"
            :stroke-dasharray="dash"
            class="transition-[stroke-dasharray,stroke] duration-500"
          />
        </svg>
      </button>

      <AnimatePresence>
        <motion.div
          v-if="open"
          id="context-card"
          role="tooltip"
          class="clay absolute right-0 bottom-full z-30 mb-3 w-64 rounded-[24px] p-5 text-left"
          :initial="{ opacity: 0, y: 6, scale: 0.98 }"
          :animate="{ opacity: 1, y: 0, scale: 1 }"
          :exit="{ opacity: 0, y: 4, scale: 0.98 }"
          :transition="{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }"
        >
          <p class="text-[13px] font-medium text-ink">Pemakaian konteks</p>

          <p class="mt-2 text-ink tabular-nums">
            <span class="text-[20px] font-semibold tracking-[-0.01em]">
              {{ usage.estimated ? "≈" : "" }}{{ full.format(usage.used) }}
            </span>
            <span class="text-[12.5px] text-muted"> dari {{ full.format(usage.limit) }} token</span>
          </p>

          <div class="clay-press mt-3 h-2 overflow-hidden rounded-full" aria-hidden="true">
            <div
              class="h-full rounded-full transition-[width,background-color] duration-500"
              :style="{ width: `${Math.max(ratio * 100, ratio > 0 ? 1 : 0)}%`, backgroundColor: color }"
            />
          </div>
          <p class="mt-1.5 text-[12px] text-muted tabular-nums">{{ percent }}% terpakai</p>

          <p v-if="usage.estimated" class="mt-3 text-[12px] leading-relaxed text-muted">
            Ini perkiraan. Angka pasti dari provider muncul setelah jawaban berikutnya.
          </p>
          <p v-if="level !== 'ok'" class="mt-3 text-[12px] leading-relaxed" :style="{ color }">
            Konteks hampir penuh. Pesan lama akan diringkas otomatis kalau fitur ringkas aktif, atau mulai chat baru.
          </p>
        </motion.div>
      </AnimatePresence>
    </div>
  </div>
</template>
