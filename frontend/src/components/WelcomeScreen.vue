<script setup>
import { motion } from "motion-v";
import { computed, ref } from "vue";
import { useProfile } from "@/composables/useProfile";

const props = defineProps({
  mode: { type: String, required: true },
  project: { type: Object, default: null }, // project sesi coding ini
});
const emit = defineEmits(["pick", "choose-project"]);

const COPY = {
  chat: {
    greeting: "Hai, {nama}.",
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

// Pengguna baru: kenalan dulu, Yuna menanyakan nama panggilannya
const { name, loaded, setName } = useProfile();
const needsName = computed(() => loaded.value && !name.value);
const ONBOARDING = {
  greeting: "Hai! Aku Yuna.",
  sub: "Sebelum mulai, kita kenalan dulu ya. Kamu mau aku panggil siapa? Nama ini aku ingat di semua obrolan, juga di Yuna Desktop.",
};
const typed = ref("");
const saving = ref(false);
const nameError = ref("");

async function submitName() {
  if (!typed.value.trim()) {
    nameError.value = "Isi nama panggilanmu dulu ya.";
    return;
  }
  saving.value = true;
  nameError.value = "";
  try {
    await setName(typed.value);
  } catch (err) {
    nameError.value = err.message;
  } finally {
    saving.value = false;
  }
}

const copy = computed(() => {
  if (needsName.value) return ONBOARDING;
  const c = COPY[props.mode] ?? COPY.chat;
  return { ...c, greeting: c.greeting.replace("{nama}", name.value || "Kak") };
});
const words = computed(() => copy.value.greeting.split(" "));

const ease = [0.22, 1, 0.36, 1];
</script>

<template>
  <section class="flex min-h-full flex-col justify-center py-16" aria-label="Mulai percakapan">
    <!-- Satu-satunya animasi otomatis: sapaan muncul kata per kata -->
    <h1
      :key="`${mode}-${needsName}`"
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
      :key="`${mode}-${needsName}-body`"
      :initial="{ opacity: 0 }"
      :animate="{ opacity: 1 }"
      :transition="{ duration: 0.6, delay: 0.35, ease }"
    >
      <p class="mt-4 max-w-[46ch] text-[16px] leading-relaxed text-muted">{{ copy.sub }}</p>

      <form v-if="needsName" class="mt-8 flex max-w-[460px] flex-col gap-2" novalidate @submit.prevent="submitName">
        <label for="onboarding-name" class="text-[14px] text-muted">Nama panggilan</label>
        <div class="flex gap-3">
          <input
            id="onboarding-name"
            v-model="typed"
            maxlength="30"
            autocomplete="given-name"
            spellcheck="false"
            placeholder="mis. Revs"
            class="clay-press min-w-0 flex-1 rounded-full px-5 py-2.5 text-[15px] text-ink outline-none focus-visible:ring-2 focus-visible:ring-accent"
            :aria-invalid="Boolean(nameError)"
            aria-describedby="onboarding-error"
          />
          <button
            type="submit"
            class="clay-accent accent-transition rounded-full px-5 py-2.5 text-[15px] font-medium disabled:opacity-60"
            :disabled="saving"
          >
            {{ saving ? "Menyimpan…" : "Kenalan" }}
          </button>
        </div>
        <p id="onboarding-error" class="min-h-[1.25em] text-[13.5px] text-red-600 dark:text-red-400" role="alert">{{ nameError }}</p>
      </form>

      <p v-else-if="mode === 'coding'" class="mt-3 text-[14px] text-muted">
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

      <ul v-if="!needsName" class="mt-10 flex flex-wrap gap-3" aria-label="Contoh pertanyaan">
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
