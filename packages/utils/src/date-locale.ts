/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { format } from "date-fns";

/**
 * Locale used to show dates to people, as a BCP 47 tag. `undefined` keeps the historical English
 * formats ("Jan 07, 2026"), so English output does not change.
 */
let displayDateLocale: string | undefined;

// app language codes that are not valid BCP 47 tags
const LANGUAGE_TO_BCP47: Record<string, string> = {
  ua: "uk",
  "ka-ge": "ka",
};

/** Sets the language dates are displayed in, from the app language code ("pt-BR", "ua", …). */
export const setDateLocale = (language: string | undefined) => {
  if (!language || language === "en" || language.startsWith("en-")) {
    displayDateLocale = undefined;
    return;
  }
  const tag = LANGUAGE_TO_BCP47[language] ?? language;
  displayDateLocale = Intl.DateTimeFormat.supportedLocalesOf([tag]).length ? tag : undefined;
};

export const getDateLocale = (): string | undefined => displayDateLocale;

// display tokens that have a natural localized equivalent; other tokens are kept as written
const LOCALIZED_TOKENS: Record<string, Intl.DateTimeFormatOptions> = {
  "MMM dd, yyyy": { day: "numeric", month: "short", year: "numeric" },
  "MMM d, yyyy": { day: "numeric", month: "short", year: "numeric" },
  "MMM dd": { day: "numeric", month: "short" },
  "MMM d": { day: "numeric", month: "short" },
  "MMM, yyyy": { month: "short", year: "numeric" },
  "MMMM yyyy": { month: "long", year: "numeric" },
  "MMM d, yyyy h:mma": { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" },
  MMM: { month: "short" },
  MMMM: { month: "long" },
};

/**
 * Formats a date for display. With a non-English locale set, the usual display tokens are rendered
 * the way that language writes dates ("7 de jan. de 2026"); any other token is formatted as given.
 */
export const formatDisplayDate = (date: Date, formatToken: string = "MMM dd, yyyy"): string => {
  const options = displayDateLocale ? LOCALIZED_TOKENS[formatToken] : undefined;
  if (options) return new Intl.DateTimeFormat(displayDateLocale, options).format(date);
  return format(date, formatToken);
};

/**
 * Formats a date range for display in the current locale, letting the language merge what both
 * ends share ("7–9 de jan. de 2026"). Returns `undefined` when no locale is set, so callers keep
 * their English formatting.
 */
export const formatLocalizedDateRange = (from: Date, to: Date): string | undefined => {
  if (!displayDateLocale) return undefined;
  const formatter = new Intl.DateTimeFormat(displayDateLocale, LOCALIZED_TOKENS["MMM dd, yyyy"]);
  return formatter.formatRange(from, to);
};

const RELATIVE_UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["year", 60 * 60 * 24 * 365],
  ["month", 60 * 60 * 24 * 30],
  ["week", 60 * 60 * 24 * 7],
  ["day", 60 * 60 * 24],
  ["hour", 60 * 60],
  ["minute", 60],
];

/**
 * "3 days ago" / "in 2 hours" in the current locale. Returns `undefined` when no locale is set, so
 * callers keep their English wording.
 */
export const formatLocalizedTimeAgo = (date: Date, now: Date = new Date()): string | undefined => {
  if (!displayDateLocale) return undefined;
  const formatter = new Intl.RelativeTimeFormat(displayDateLocale, { numeric: "auto" });
  const seconds = Math.round((date.getTime() - now.getTime()) / 1000);
  for (const [unit, unitSeconds] of RELATIVE_UNITS) {
    if (Math.abs(seconds) >= unitSeconds) return formatter.format(Math.round(seconds / unitSeconds), unit);
  }
  // under a minute reads as "now" rather than a count of seconds
  return formatter.format(0, "second");
};

/** Date-picker label formatters, structurally compatible with react-day-picker's `formatters`. */
export type TCalendarFormatters = {
  formatCaption: (month: Date) => string;
  formatWeekdayName: (weekday: Date) => string;
  formatMonthDropdown: (month: Date) => string;
};

// month names are lowercase in many languages; a calendar heading reads better capitalized
const capitalize = (value: string, locale: string) =>
  value ? value.charAt(0).toLocaleUpperCase(locale) + value.slice(1) : value;

/**
 * Month, weekday and caption labels for the date picker in the current locale. Returns `undefined`
 * when no locale is set, so the picker keeps its English labels.
 */
export const getCalendarFormatters = (): TCalendarFormatters | undefined => {
  const locale = displayDateLocale;
  if (!locale) return undefined;
  const caption = new Intl.DateTimeFormat(locale, { month: "long", year: "numeric" });
  const weekday = new Intl.DateTimeFormat(locale, { weekday: "short" });
  const month = new Intl.DateTimeFormat(locale, { month: "short" });
  return {
    formatCaption: (date) => capitalize(caption.format(date), locale),
    formatWeekdayName: (date) => capitalize(weekday.format(date), locale),
    formatMonthDropdown: (date) => capitalize(month.format(date), locale),
  };
};
