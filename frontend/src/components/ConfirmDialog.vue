<script setup>
import { useEventListener } from "@vueuse/core";
import { AnimatePresence, motion } from "motion-v";
import { nextTick, ref, watch } from "vue";

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, required: true },
  message: { type: String, default: "" },
  confirmLabel: { type: String, default: "Hapus" },
  cancelLabel: { type: String, default: "Batal" },
});
const emit = defineEmits(["confirm", "cancel"]);

const cancelButton = ref(null);

// Aksi berbahaya: fokus awal di tombol Batal
watch(
  () => props.open,
  async (open) => {
    if (!open) return;
    await nextTick();
    const el = cancelButton.value?.$el ?? cancelButton.value;
    el?.focus?.();
  },
);

useEventListener(window, "keydown", (e) => {
  if (props.open && e.key === "Escape") emit("cancel");
});

const ease = [0.22, 1, 0.36, 1];
</script>

<template>
  <Teleport to="body">
    <AnimatePresence>
      <motion.div
        v-if="open"
        key="confirm"
        class="fixed inset-0 z-[60] grid place-items-center p-4"
        :exit="{ opacity: 1, transition: { duration: 0.2 } }"
      >
        <motion.div
          class="absolute inset-0 bg-ink/30 backdrop-blur-[2px]"
          :initial="{ opacity: 0 }"
          :animate="{ opacity: 1 }"
          :exit="{ opacity: 0 }"
          :transition="{ duration: 0.2 }"
          @click="emit('cancel')"
        />
        <motion.div
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="confirm-title"
          aria-describedby="confirm-message"
          class="clay relative w-full max-w-[380px] rounded-[28px] p-7"
          :initial="{ opacity: 0, scale: 0.96, y: 8 }"
          :animate="{ opacity: 1, scale: 1, y: 0 }"
          :exit="{ opacity: 0, scale: 0.97, y: 4 }"
          :transition="{ duration: 0.22, ease }"
        >
          <h2 id="confirm-title" class="font-serif text-[21px] leading-snug font-medium tracking-[-0.01em]">
            {{ title }}
          </h2>
          <p v-if="message" id="confirm-message" class="mt-2 text-[14px] leading-relaxed text-muted">
            {{ message }}
          </p>
          <div class="mt-6 flex justify-end gap-2">
            <button
              ref="cancelButton"
              class="clay-sm rounded-full px-5 py-2 text-[14px] text-ink"
              @click="emit('cancel')"
            >
              {{ cancelLabel }}
            </button>
            <button
              class="clay-sm rounded-full bg-danger px-5 py-2 text-[14px] font-medium text-paper"
              @click="emit('confirm')"
            >
              {{ confirmLabel }}
            </button>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  </Teleport>
</template>
