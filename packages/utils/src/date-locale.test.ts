/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, describe, expect, it } from "vitest";
import { formatDisplayDate, formatLocalizedTimeAgo, getDateLocale, setDateLocale } from "./date-locale";
import { calculateTimeAgo, formatDateRange, renderFormattedDate, renderFormattedDateWithoutYear } from "./datetime";

const date = new Date(2026, 0, 7);

describe("date locale", () => {
  afterEach(() => setDateLocale(undefined));

  it("keeps the English formats when no locale (or English) is set", () => {
    expect(renderFormattedDate(date)).toBe("Jan 07, 2026");
    setDateLocale("en");
    expect(getDateLocale()).toBeUndefined();
    expect(renderFormattedDateWithoutYear(date)).toBe("Jan 07");
    expect(formatDateRange(date, new Date(2026, 0, 9))).toBe("Jan 07 - 09, 2026");
  });

  it("writes dates the way the language does", () => {
    setDateLocale("pt-BR");
    expect(renderFormattedDate(date)).toBe("7 de jan. de 2026");
    expect(renderFormattedDateWithoutYear(date)).toBe("7 de jan.");
    expect(formatDisplayDate(date, "MMM, yyyy")).toBe("jan. de 2026");
    setDateLocale("de");
    expect(renderFormattedDate(date)).toBe("7. Jan. 2026");
    // date and time (the work item audit trail) uses the language's 24-hour clock where it has one
    setDateLocale("pt-BR");
    expect(renderFormattedDate(new Date(2026, 0, 7, 15, 26), "MMM d, yyyy h:mma")).toBe("7 de jan. de 2026, 15:26");
  });

  it("maps app language codes that are not BCP 47", () => {
    setDateLocale("ua");
    expect(getDateLocale()).toBe("uk");
    setDateLocale("ka-ge");
    expect(getDateLocale()).toBe("ka");
  });

  it("keeps explicit non-display tokens as written", () => {
    setDateLocale("pt-BR");
    expect(renderFormattedDate(date, "yyyy-MM-dd")).toBe("2026-01-07");
  });

  it("merges ranges in the language's own style", () => {
    setDateLocale("pt-BR");
    // Intl puts thin spaces around the dash
    expect(formatDateRange(date, new Date(2026, 0, 9)).replace(/\s/g, " ")).toBe("7 – 9 de jan. de 2026");
  });

  it("says how long ago in the language", () => {
    setDateLocale("pt-BR");
    const now = new Date(2026, 0, 10, 12);
    expect(formatLocalizedTimeAgo(new Date(2026, 0, 7, 12), now)).toBe("há 3 dias");
    expect(formatLocalizedTimeAgo(new Date(2026, 0, 10, 11, 59, 40), now)).toBe("agora");
    setDateLocale(undefined);
    expect(formatLocalizedTimeAgo(date, now)).toBeUndefined();
    expect(calculateTimeAgo(new Date(Date.now() - 3 * 24 * 3600 * 1000))).toBe("3 days ago");
  });
});
