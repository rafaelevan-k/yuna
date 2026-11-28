<script setup>
import { motion } from "motion-v";
import { computed } from "vue";

const props = defineProps({
  mode: { type: String, required: true },
  project: { type: Object, default: null }, // status RAG
});
const emit = defineEmits(["pick", "open-settings"]);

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
      "Jelaskan struktur project yang sudah di-index",
      "Cari bagian kode yang rawan bug",
      "Bikinin unit test untuk fungsi yang paling penting",
    ],
  },
};

const copy = computed(() => COPY[props.mode] ?? COPY.chat);
const words = computed(() => copy.value.greeting.split(" "));
const projectName = computed(() => props.project?.root?.split(/[\\/]/).filter(Boolean).pop());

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
        <template v-if="project?.indexed">
          Project aktif: <span class="text-ink">{{ projectName }}</span> ({{ project.files }} file)
        </template>
        <template v-else>
          Belum ada project yang di-index, jadi aku belum bisa lihat kodenya.
          <button class="accent-transition text-accent underline underline-offset-4" @click="emit('open-settings')">
            Index project
          </button>
        </template>
      </p>

      <ul class="mt-10 flex flex-col items-start gap-1" aria-label="Contoh pertanyaan">
        <li v-for="p in copy.prompts" :key="p">
          <button
            class="group -mx-3 flex items-center gap-3 rounded-lg px-3 py-2 text-left text-[15px] text-ink/80 transition-colors hover:bg-accent-soft hover:text-ink"
            @click="emit('pick', p)"
          >
            <span
              class="accent-transition h-1.5 w-1.5 shrink-0 rounded-full bg-accent/60 transition-transform group-hover:scale-150"
            />
            {{ p }}
          </button>
        </li>
      </ul>
    </motion.div>
  </section>
</template>
