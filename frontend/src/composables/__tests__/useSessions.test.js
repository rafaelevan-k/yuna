import { describe, expect, it } from "vitest";
import { groupByRecency } from "@/composables/useSessions";

describe("groupByRecency", () => {
  it("groups sessions into today, yesterday, last 7 days and older", () => {
    const now = new Date(2026, 10, 29, 15, 0);
    const at = (d, h = 10) => new Date(2026, 10, d, h).toISOString();
    const groups = groupByRecency(
      [
        { id: "a", updated_at: at(29, 9) },
        { id: "b", updated_at: at(28, 23) },
        { id: "c", updated_at: at(24) },
        { id: "d", updated_at: at(1) },
      ],
      now,
    );
    expect(groups.map((g) => [g.label, g.items.map((s) => s.id)])).toEqual([
      ["Hari ini", ["a"]],
      ["Kemarin", ["b"]],
      ["7 hari terakhir", ["c"]],
      ["Lebih lama", ["d"]],
    ]);
  });

  it("omits empty groups", () => {
    const now = new Date(2026, 10, 29, 15, 0);
    const groups = groupByRecency([{ id: "a", updated_at: now.toISOString() }], now);
    expect(groups.map((g) => g.label)).toEqual(["Hari ini"]);
  });
});
