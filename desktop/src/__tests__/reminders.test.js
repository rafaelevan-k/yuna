import { describe, expect, it } from "vitest";
import { reminderLine } from "../reminders.js";

describe("reminderLine", () => {
  const due = new Date(2026, 11, 11, 15, 0).toISOString();
  it("tepat waktu, dengan nama panggilan", () => {
    expect(reminderLine({ text: "minum obat", due_at: due, late_seconds: 3 }, "Revs")).toBe("Revs, waktunya minum obat!");
    expect(reminderLine({ text: " ", due_at: due })).toBe("Kak, ini pengingat yang kamu minta tadi!");
  });
  it("terlambat menyebut jam aslinya", () => {
    expect(reminderLine({ text: "meeting", due_at: due, late_seconds: 600 }, "Revs")).toBe(
      "Revs, maaf telat! Tadi jam 15.00 kamu minta diingatkan: meeting.",
    );
    expect(reminderLine({ text: "", due_at: due, late_seconds: 600 }, "Revs")).toBe("Revs, maaf telat! Ada pengingat dari tadi jam 15.00.");
  });
});
