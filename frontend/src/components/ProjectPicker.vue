<script setup>
import { onClickOutside } from "@vueuse/core";
import { Check, FolderGit2, FolderOpen, LoaderCircle, Lock, RotateCw } from "lucide-vue-next";
import { AnimatePresence, motion } from "motion-v";
import { computed, ref } from "vue";
import { pickFolder } from "@/api/client";

/** Pemilih project untuk sesi coding: project terakhir, atau Browse (dialog Windows) yang langsung dipakai. */
const props = defineProps({
  project: { type: Object, default: null },
  recent: { type: Array, default: () => [] },
  locked: { type: Boolean, default: false },
  choose: { type: Function, required: true }, // (path) => Promise
  reindex: { type: Function, required: true },
  refreshRecent: { type: Function, required: true },
});

const open = ref(false);
const root = ref(null);
onClickOutside(root, () => (open.value = false));

const busy = ref(""); // "" | "browse" (dialog terbuka) | "applying" | path project terakhir yang sedang dipilih
const error = ref("");

const status = computed(() => {
  const p = props.project;
  if (!p) return "Pilih project";
  if (p.state === "indexing") return "Membaca kode…";
  if (p.state === "ready") return `${p.files} file`;
  if (p.state === "missing") return "Folder hilang";
  if (p.state === "error") return "Gagal dibaca";
  return "";
});
const problem = computed(() => ["missing", "error"].includes(props.project?.state));

async function toggle() {
  open.value = !open.value;
  if (!open.value) return;
  error.value = "";
  props.refreshRecent();
}

async function apply(target, key) {
  busy.value = key;
  error.value = "";
  try {
    await props.choose(target);
    open.value = false;
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = "";
  }
}

/** Dialog pilih folder Windows (dibuka oleh backend di PC ini); folder yang dipilih langsung dipakai. */
async function browse() {
  busy.value = "browse";
  error.value = "";
  let picked = null;
  try {
    ({ path: picked } = await pickFolder(props.project?.root || ""));
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = "";
  }
  if (picked) await apply(picked, "applying");
}

defineExpose({ show: () => !open.value && toggle() });

const ease = [0.22, 1, 0.36, 1];
</script>

<template>
  <div ref="root" class="relative min-w-0">
    <button
      type="button"
      class="clay-sm flex max-w-full items-center gap-2 rounded-full py-1.5 pr-3.5 pl-3 text-[12.5px]"
      :class="problem ? 'text-danger' : 'text-muted hover:text-ink'"
      :aria-expanded="open"
      aria-controls="project-card"
      :title="project?.root ?? 'Pilih folder project untuk sesi ini'"
      @click="toggle"
      @keydown.esc="open = false"
    >
      <FolderGit2 :size="14" :stroke-width="1.9" class="shrink-0 text-[var(--kunyit)]" />
      <span class="truncate text-ink">{{ project?.name ?? "Belum ada project" }}</span>
      <LoaderCircle v-if="project?.state === 'indexing'" :size="12" class="shrink-0 animate-spin" />
      <span v-if="project" class="shrink-0">· {{ status }}</span>
      <Lock v-if="locked && project" :size="11" class="shrink-0" aria-label="dikunci" />
    </button>

    <AnimatePresence>
      <motion.div
        v-if="open"
        id="project-card"
        key="card"
        role="dialog"
        aria-label="Project sesi ini"
        class="clay absolute bottom-full left-0 z-30 mb-2 w-[min(400px,calc(100vw-2rem))] rounded-[22px] p-4 text-[13.5px]"
        :initial="{ opacity: 0, y: 6, scale: 0.98 }"
        :animate="{ opacity: 1, y: 0, scale: 1 }"
        :exit="{ opacity: 0, y: 6, scale: 0.98 }"
        :transition="{ duration: 0.22, ease }"
        @keydown.esc="open = false"
      >
        <p class="font-medium text-ink">Project sesi ini</p>

        <!-- Sudah ada percakapan: project dikunci -->
        <template v-if="locked && project">
          <p class="mt-1 text-muted">Project dikunci untuk sesi ini. Mulai chat baru untuk memakai project lain.</p>
          <div class="clay-press mt-3 rounded-2xl p-3">
            <p class="truncate text-ink" :title="project.root">{{ project.root }}</p>
            <p class="text-[12.5px]" :class="problem ? 'text-danger' : 'text-muted'">
              {{ project.error || status }}
            </p>
          </div>
          <button
            type="button"
            class="mt-3 flex items-center gap-1.5 text-[13px] text-muted hover:text-ink disabled:opacity-50"
            :disabled="project.state === 'indexing' || project.state === 'missing'"
            @click="reindex"
          >
            <RotateCw :size="13" /> Baca ulang kode project
          </button>
        </template>

        <template v-else>
          <p class="mt-1 text-muted">Yuna membaca kode yang relevan dari folder ini di setiap pertanyaan.</p>

          <!-- Project terakhir -->
          <ul
            v-if="recent.length"
            class="mt-3 flex max-h-[200px] flex-col gap-1 overflow-y-auto"
            aria-label="Project terakhir"
          >
            <li v-for="p in recent" :key="p.root">
              <button
                type="button"
                class="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left hover:bg-paper disabled:opacity-50"
                :disabled="p.state === 'missing' || !!busy"
                :aria-current="p.root === project?.root"
                @click="apply(p.root, p.root)"
              >
                <LoaderCircle v-if="busy === p.root" :size="15" class="shrink-0 animate-spin text-muted" />
                <Check v-else-if="p.root === project?.root" :size="15" class="accent-transition shrink-0 text-accent" />
                <FolderGit2 v-else :size="15" :stroke-width="1.75" class="shrink-0 text-muted" />
                <span class="min-w-0">
                  <span class="block truncate text-ink">{{ p.name }}</span>
                  <span class="block truncate text-[12px] text-muted" :title="p.root">
                    {{ p.state === "missing" ? "Folder sudah tidak ada · " : "" }}{{ p.root }}
                  </span>
                </span>
              </button>
            </li>
          </ul>

          <!-- Folder lain: dialog pilih folder Windows -->
          <div class="mt-3 border-t border-line pt-3">
            <button
              type="button"
              class="clay-sm flex w-full items-center justify-center gap-2 rounded-full py-2.5 text-ink disabled:opacity-60"
              :disabled="!!busy"
              @click="browse"
            >
              <LoaderCircle v-if="busy === 'browse' || busy === 'applying'" :size="15" class="animate-spin" />
              <FolderOpen v-else :size="15" :stroke-width="1.75" />
              {{
                busy === "browse"
                  ? "Pilih folder di jendela yang terbuka…"
                  : busy === "applying"
                    ? "Memakai folder…"
                    : "Browse folder…"
              }}
            </button>
          </div>
        </template>

        <p v-if="error" class="mt-2 text-[13px] text-danger" role="alert">{{ error }}</p>
      </motion.div>
    </AnimatePresence>
  </div>
</template>
