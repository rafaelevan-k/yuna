import { describe, expect, it } from "vitest";
import { eventLine } from "./calendar.js";

describe("eventLine", () => {
  it("says how long until the event and where", () => {
    expect(eventLine({ title: "Rapat tim", minutes_left: 10, location: "Zoom" }, "Revs")).toBe(
      "Revs, 10 menit lagi ada Rapat tim di Zoom!",
    );
  });
  it("uses hours for whole hours", () => {
    expect(eventLine({ title: "Dentist", minutes_left: 60 }, "Revs")).toBe("Revs, 1 jam lagi ada Dentist!");
  });
  it("never says zero minutes or an empty title", () => {
    expect(eventLine({ title: " ", minutes_left: 0 }, "Revs")).toBe("Revs, 1 menit lagi ada acara di kalendermu!");
  });
});
