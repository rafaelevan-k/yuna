<script setup>
import { motion } from "motion-v";
import { computed } from "vue";

const props = defineProps({
  mode: { type: String, required: true },
  project: { type: Object, default: null }, // project sesi coding ini
});
const emit = defineEmits(["pick", "choose-project"]);

const COPY = {
  chat: {
    greeting: "Hai, Revs.",
    sub: "Lagi mikirin apa? Aku bisa cari info terbaru, baca file kamu, atau sekadar nemenin ngobrol.",
    prompts: [
      "Ringkas file yang terakhir aku upload",
      "Ada berita teknologi apa hari ini?",
      "Bantu aku bikin rencana belajar minggu ini",
    ],
  },
  coding: {
    greeting: "Mau ngoding apa?",
    sub: "Tanya soal kode, arsitektur, atau error yang lagi bikin pusing.",
    prompts: [
      "Jelaskan struktur project ini",
      "Cari bagian kode yang rawan bug",
      "Bikinin unit test untuk fungsi yang paling penting",
    ],
  },
};

const copy = computed(() => COPY[props.mode] ?? COPY.chat);
const words = computed(() => copy.value.greeting.split(" "));

const ease = [0.22, 1, 0.36, 1];
</script>

<template>
  <section class="flex min-h-full flex-col justify-center py-16" aria-label="Mulai percakapan">
    <!-- Satu-satunya animasi otomatis: sapaan muncul kata per kata -->
    <h1
      :key="mode"
      class="font-serif text-[44px] leading-[1.05] font-medium tracking-[-0.025em] sm:text-[64px]"
      :aria-label="copy.greeting"
    >
      <motion.span
        v-for="(word, i) in words"
        :key="word + i"
        class="inline-block whitespace-pre"
        :initial="{ opacity: 0, y: 18, filter: 'blur(8px)' }"
        :animate="{ opacity: 1, y: 0, filter: 'blur(0px)' }"
        :transition="{ duration: 0.7, delay: 0.08 + i * 0.09, ease }"
        aria-hidden="true"
        >{{ word }}{{ i < words.length - 1 ? " " : "" }}</motion.span
      >
    </h1>

    <motion.div
      :key="`${mode}-body`"
      :initial="{ opacity: 0 }"
      :animate="{ opacity: 1 }"
      :transition="{ duration: 0.6, delay: 0.35, ease }"
    >
      <p class="mt-4 max-w-[46ch] text-[16px] leading-relaxed text-muted">{{ copy.sub }}</p>

      <p v-if="mode === 'coding'" class="mt-3 text-[14px] text-muted">
        <template v-if="project">
          Project sesi ini: <span class="text-ink">{{ project.name }}</span>
          <template v-if="project.state === 'ready'"> ({{ project.files }} file)</template>
          <template v-else-if="project.state === 'indexing'"> (lagi aku baca…)</template>
          ·
          <button class="accent-transition text-accent underline underline-offset-4" @click="emit('choose-project')">
            Ganti
          </button>
        </template>
        <template v-else>
          Pilih folder project dulu supaya aku bisa lihat kodenya.
          <button class="accent-transition text-accent underline underline-offset-4" @click="emit('choose-project')">
            Pilih project
          </button>
        </template>
      </p>

      <ul class="mt-10 flex flex-wrap gap-3" aria-label="Contoh pertanyaan">
        <li v-for="p in copy.prompts" :key="p">
          <button
            class="clay-sm group flex items-center gap-2.5 rounded-full py-2.5 pr-5 pl-4 text-left text-[14.5px] text-ink/85 hover:text-ink"
            @click="emit('pick', p)"
          >
            <span
              class="accent-transition h-2 w-2 shrink-0 rounded-full bg-accent shadow-[inset_1px_1px_1px_rgb(255_255_255/0.4)]"
            />
            {{ p }}
          </button>
        </li>
      </ul>
    </motion.div>
  </section>
</template>
