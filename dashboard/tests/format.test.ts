import { describe, expect, it } from "vitest";
import { formatCurrency, formatDateLabel, formatPercent, formatRelativeAge } from "@/lib/format";

describe("format helpers", () => {
  it("formats currency safely", () => {
    expect(formatCurrency(0)).toBe("—");
    expect(formatCurrency(1250)).toBe("$1,250");
  });

  it("formats deadlines as readable labels", () => {
    expect(formatDateLabel(null)).toBe("—");
    expect(formatDateLabel(new Date().toISOString().slice(0, 10))).toMatch(/Today|Tomorrow/);
    expect(formatDateLabel("2099-03-27")).toBe("Mar 27, 2099");
  });

  it("formats percentages with one decimal place", () => {
    expect(formatPercent(0)).toBe("0.0%");
    expect(formatPercent(0.873)).toBe("87.3%");
  });

  it("formats relative age for system events", () => {
    expect(formatRelativeAge(new Date("2026-03-27T00:00:00Z").toISOString(), new Date("2026-03-27T01:00:00Z").toISOString())).toMatch(/1h/);
  });
});
