<script setup>
import { Check, PanelLeftClose, Pencil, SquarePen, Trash2 } from "lucide-vue-next";
import { AnimatePresence, motion } from "motion-v";
import { nextTick, ref } from "vue";
import ConfirmDialog from "@/components/ConfirmDialog.vue";

defineProps({
  groups: { type: Array, required: true },
  activeId: { type: String, default: "" },
  mode: { type: String, required: true },
  loaded: { type: Boolean, default: false },
});
const emit = defineEmits(["select", "new-chat", "rename", "delete", "close"]);

// Ganti nama langsung di tempat
const editingId = ref(null);
const draft = ref("");
const editInput = ref(null);

async function startEdit(s) {
  editingId.value = s.id;
  draft.value = s.title;
  await nextTick();
  const el = Array.isArray(editInput.value) ? editInput.value[0] : editInput.value;
  el?.focus();
  el?.select();
}

function commitEdit(s) {
  const title = draft.value.trim();
  if (editingId.value === s.id && title && title !== s.title) emit("rename", s.id, title);
  editingId.value = null;
}

// Hapus: konfirmasi lewat dialog di tengah layar
const pendingDelete = ref(null);

function confirmDelete() {
  emit("delete", pendingDelete.value.id);
  pendingDelete.value = null;
}

const ease = [0.22, 1, 0.36, 1];
</script>

<template>
  <nav class="flex h-full w-full flex-col" :aria-label="`Riwayat ${mode === 'coding' ? 'Coding' : 'Chat'}`">
    <!-- Sejajar dengan top bar: wordmark di kiri, tombol sembunyikan di kanan -->
    <div class="flex h-16 shrink-0 items-center justify-between pr-3 pl-6">
      <span class="font-serif text-[26px] leading-none font-semibold tracking-[-0.02em]">Yuna</span>
      <button
        class="grid h-9 w-9 place-items-center rounded-lg text-muted hover:bg-ink/5 hover:text-ink"
        aria-label="Sembunyikan riwayat"
        title="Sembunyikan riwayat"
        @click="emit('close')"
      >
        <PanelLeftClose :size="18" :stroke-width="1.75" />
      </button>
    </div>

    <div class="shrink-0 px-3 pb-3">
      <button
        class="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-[14px] text-ink transition-colors hover:bg-ink/5"
        @click="emit('new-chat')"
      >
        <SquarePen :size="17" :stroke-width="1.75" class="accent-transition text-accent" />
        Chat baru
      </button>
    </div>

    <div class="thin-scroll min-h-0 flex-1 overflow-y-auto px-3 pb-4" data-lenis-prevent>
      <p v-if="loaded && !groups.length" class="px-3 pt-2 text-[13px] leading-relaxed text-muted">
        Belum ada percakapan {{ mode === "coding" ? "coding" : "" }}. Percakapan yang kamu mulai akan muncul di sini.
      </p>

      <section v-for="group in groups" :key="group.label" class="mt-3 first:mt-0">
        <h2 class="px-3 pb-1 text-[12px] text-muted">{{ group.label }}</h2>
        <ul>
          <motion.li
            v-for="s in group.items"
            :key="s.id"
            layout="position"
            :transition="{ duration: 0.3, ease }"
            class="group relative"
          >
            <!-- Mode ganti nama -->
            <form
              v-if="editingId === s.id"
              class="flex items-center gap-1 rounded-xl bg-surface py-1 pr-1 pl-2 ring-1 ring-line"
              @submit.prevent="commitEdit(s)"
            >
              <input
                ref="editInput"
                v-model="draft"
                maxlength="60"
                class="min-w-0 flex-1 bg-transparent py-1 text-[14px] outline-none"
                aria-label="Judul sesi"
                @keydown.esc="editingId = null"
                @blur="commitEdit(s)"
              />
              <button
                type="submit"
                class="grid h-7 w-7 place-items-center rounded-md text-muted hover:text-ink"
                aria-label="Simpan judul"
              >
                <Check :size="15" />
              </button>
            </form>

            <!-- Baris biasa -->
            <template v-else>
              <button
                class="block w-full rounded-xl py-2 pr-16 pl-3 text-left text-[14px] transition-colors"
                :class="
                  s.id === activeId
                    ? 'accent-transition bg-accent-soft text-ink'
                    : 'text-ink/80 hover:bg-ink/5 hover:text-ink'
                "
                :aria-current="s.id === activeId ? 'page' : undefined"
                @click="emit('select', s.id)"
              >
                <AnimatePresence mode="wait" :initial="false">
                  <motion.span
                    :key="s.title"
                    class="block truncate"
                    :initial="{ opacity: 0, y: 3 }"
                    :animate="{ opacity: 1, y: 0 }"
                    :exit="{ opacity: 0, y: -3 }"
                    :transition="{ duration: 0.25 }"
                    :title="s.title"
                  >
                    {{ s.title }}
                  </motion.span>
                </AnimatePresence>
              </button>
              <div
                class="absolute inset-y-0 right-1.5 flex items-center gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100"
                :class="s.id === activeId && 'max-md:opacity-100'"
              >
                <button
                  class="grid h-7 w-7 place-items-center rounded-md text-muted hover:bg-ink/5 hover:text-ink"
                  :aria-label="`Ganti judul ${s.title}`"
                  title="Ganti judul"
                  @click="startEdit(s)"
                >
                  <Pencil :size="14" :stroke-width="1.75" />
                </button>
                <button
                  class="grid h-7 w-7 place-items-center rounded-md text-muted hover:bg-ink/5 hover:text-danger"
                  :aria-label="`Hapus ${s.title}`"
                  title="Hapus"
                  @click="
                    editingId = null;
                    pendingDelete = s;
                  "
                >
                  <Trash2 :size="14" :stroke-width="1.75" />
                </button>
              </div>
            </template>
          </motion.li>
        </ul>
      </section>
    </div>

    <ConfirmDialog
      :open="!!pendingDelete"
      title="Hapus percakapan ini?"
      :message="pendingDelete ? `“${pendingDelete.title}” dan seluruh pesannya akan dihapus permanen.` : ''"
      confirm-label="Hapus"
      @confirm="confirmDelete"
      @cancel="pendingDelete = null"
    />
  </nav>
</template>
