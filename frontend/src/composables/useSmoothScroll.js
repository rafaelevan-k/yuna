import Lenis from "lenis";
import { onBeforeUnmount, onMounted, ref } from "vue";

const NEAR_BOTTOM_PX = 120;

/**
 * Smooth scroll (Lenis) untuk daftar pesan.
 * - Menempel ke bawah selama user memang sedang di bawah (mis. saat Yuna menulis).
 * - Kalau user scroll ke atas, tidak ditarik paksa; `atBottom` jadi false.
 * - prefers-reduced-motion → scroll native tanpa animasi.
 */
export function useSmoothScroll(wrapperRef, contentRef) {
  const atBottom = ref(true);
  const scrolled = ref(false); // untuk garis bawah top bar
  let lenis = null;

  const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  function measure() {
    const el = wrapperRef.value;
    if (!el) return;
    atBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX;
    scrolled.value = el.scrollTop > 4;
  }

  function scrollToBottom({ immediate = false } = {}) {
    const el = wrapperRef.value;
    if (!el) return;
    if (lenis) {
      lenis.resize();
      lenis.scrollTo("bottom", { immediate, duration: 0.9, force: true });
    } else {
      el.scrollTo({ top: el.scrollHeight, behavior: immediate ? "auto" : "smooth" });
    }
  }

  /** Dipanggil saat konten bertambah: ikut turun hanya kalau user sedang di bawah. */
  function follow() {
    if (atBottom.value) scrollToBottom({ immediate: !lenis });
  }

  onMounted(() => {
    wrapperRef.value?.addEventListener("scroll", measure, { passive: true });
    if (reducedMotion() || !wrapperRef.value || !contentRef.value) return;
    lenis = new Lenis({
      wrapper: wrapperRef.value,
      content: contentRef.value,
      autoRaf: true,
      lerp: 0.12,
      smoothWheel: true,
      // blok kode yang bisa di-scroll horizontal tetap native
      prevent: (node) => node.nodeName === "PRE",
    });
  });

  onBeforeUnmount(() => {
    wrapperRef.value?.removeEventListener("scroll", measure);
    lenis?.destroy();
  });

  return { atBottom, scrolled, scrollToBottom, follow };
}
