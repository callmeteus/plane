/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// types
import type { WeekMonthDataType, ChartDataType, TGanttViews } from "@plane/types";
import { EStartOfTheWeek } from "@plane/types";

// Week day and month entries keep English identifiers (`shortTitle`/`title`) for logic; display text is
// rendered from the translation keys in `i18n_title` / `i18n_short_title`.
export type TGanttLabelData = WeekMonthDataType & { i18n_title: string; i18n_short_title: string };

// constants
export const generateWeeks = (startOfWeek: EStartOfTheWeek = EStartOfTheWeek.SUNDAY): TGanttLabelData[] => [
  ...weeks.slice(startOfWeek),
  ...weeks.slice(0, startOfWeek),
];

export const weeks: TGanttLabelData[] = [
  {
    key: 0,
    shortTitle: "sun",
    title: "sunday",
    abbreviation: "Su",
    i18n_title: "calendar.days.sunday",
    i18n_short_title: "calendar.days_short.sun",
  },
  {
    key: 1,
    shortTitle: "mon",
    title: "monday",
    abbreviation: "M",
    i18n_title: "calendar.days.monday",
    i18n_short_title: "calendar.days_short.mon",
  },
  {
    key: 2,
    shortTitle: "tue",
    title: "tuesday",
    abbreviation: "T",
    i18n_title: "calendar.days.tuesday",
    i18n_short_title: "calendar.days_short.tue",
  },
  {
    key: 3,
    shortTitle: "wed",
    title: "wednesday",
    abbreviation: "W",
    i18n_title: "calendar.days.wednesday",
    i18n_short_title: "calendar.days_short.wed",
  },
  {
    key: 4,
    shortTitle: "thurs",
    title: "thursday",
    abbreviation: "Th",
    i18n_title: "calendar.days.thursday",
    i18n_short_title: "calendar.days_short.thu",
  },
  {
    key: 5,
    shortTitle: "fri",
    title: "friday",
    abbreviation: "F",
    i18n_title: "calendar.days.friday",
    i18n_short_title: "calendar.days_short.fri",
  },
  {
    key: 6,
    shortTitle: "sat",
    title: "saturday",
    abbreviation: "Sa",
    i18n_title: "calendar.days.saturday",
    i18n_short_title: "calendar.days_short.sat",
  },
];

export const months: TGanttLabelData[] = [
  {
    key: 0,
    shortTitle: "jan",
    title: "january",
    abbreviation: "Jan",
    i18n_title: "calendar.months.january",
    i18n_short_title: "calendar.months_short.jan",
  },
  {
    key: 1,
    shortTitle: "feb",
    title: "february",
    abbreviation: "Feb",
    i18n_title: "calendar.months.february",
    i18n_short_title: "calendar.months_short.feb",
  },
  {
    key: 2,
    shortTitle: "mar",
    title: "march",
    abbreviation: "Mar",
    i18n_title: "calendar.months.march",
    i18n_short_title: "calendar.months_short.mar",
  },
  {
    key: 3,
    shortTitle: "apr",
    title: "april",
    abbreviation: "Apr",
    i18n_title: "calendar.months.april",
    i18n_short_title: "calendar.months_short.apr",
  },
  {
    key: 4,
    shortTitle: "may",
    title: "may",
    abbreviation: "May",
    i18n_title: "calendar.months.may",
    i18n_short_title: "calendar.months_short.may",
  },
  {
    key: 5,
    shortTitle: "jun",
    title: "june",
    abbreviation: "Jun",
    i18n_title: "calendar.months.june",
    i18n_short_title: "calendar.months_short.jun",
  },
  {
    key: 6,
    shortTitle: "jul",
    title: "july",
    abbreviation: "Jul",
    i18n_title: "calendar.months.july",
    i18n_short_title: "calendar.months_short.jul",
  },
  {
    key: 7,
    shortTitle: "aug",
    title: "august",
    abbreviation: "Aug",
    i18n_title: "calendar.months.august",
    i18n_short_title: "calendar.months_short.aug",
  },
  {
    key: 8,
    shortTitle: "sept",
    title: "september",
    abbreviation: "Sept",
    i18n_title: "calendar.months.september",
    i18n_short_title: "calendar.months_short.sep",
  },
  {
    key: 9,
    shortTitle: "oct",
    title: "october",
    abbreviation: "Oct",
    i18n_title: "calendar.months.october",
    i18n_short_title: "calendar.months_short.oct",
  },
  {
    key: 10,
    shortTitle: "nov",
    title: "november",
    abbreviation: "Nov",
    i18n_title: "calendar.months.november",
    i18n_short_title: "calendar.months_short.nov",
  },
  {
    key: 11,
    shortTitle: "dec",
    title: "december",
    abbreviation: "Dec",
    i18n_title: "calendar.months.december",
    i18n_short_title: "calendar.months_short.dec",
  },
];

export const quarters: WeekMonthDataType[] = [
  { key: 0, shortTitle: "Q1", title: "Jan - Mar", abbreviation: "Q1" },
  { key: 1, shortTitle: "Q2", title: "Apr - Jun", abbreviation: "Q2" },
  { key: 2, shortTitle: "Q3", title: "Jul - Sept", abbreviation: "Q3" },
  { key: 3, shortTitle: "Q4", title: "Oct - Dec", abbreviation: "Q4" },
];

/** Display label for a week header range, e.g. "Jan 2026 - Feb 2026" */
export const getWeekMonthRangeLabel = (
  block: { startMonth: number; startYear: number; endMonth: number; endYear: number },
  translate: (key: string) => string
) => {
  const start = `${translate(months[block.startMonth].i18n_short_title)} ${block.startYear}`;
  if (block.startMonth === block.endMonth) return start;
  return `${start} - ${translate(months[block.endMonth].i18n_short_title)} ${block.endYear}`;
};

/** Display label for a quarter, e.g. "Jan - Mar" */
export const getQuarterMonthsRangeLabel = (quarterNumber: number, translate: (key: string) => string) =>
  `${translate(months[quarterNumber * 3].i18n_short_title)} - ${translate(months[quarterNumber * 3 + 2].i18n_short_title)}`;

export const charCapitalize = (word: string) => `${word.charAt(0).toUpperCase()}${word.substring(1)}`;

export const bindZero = (value: number) => (value > 9 ? `${value}` : `0${value}`);

export const timePreview = (date: Date) => {
  let hours = date.getHours();
  const amPm = hours >= 12 ? "PM" : "AM";
  hours = hours % 12;
  hours = hours ? hours : 12;

  let minutes: number | string = date.getMinutes();
  minutes = bindZero(minutes);

  return `${bindZero(hours)}:${minutes} ${amPm}`;
};

export const datePreview = (date: Date, includeTime: boolean = false) => {
  const day = date.getDate();
  let month: number | WeekMonthDataType = date.getMonth();
  month = months[month];
  const year = date.getFullYear();

  return `${charCapitalize(month?.shortTitle)} ${day}, ${year}${includeTime ? `, ${timePreview(date)}` : ``}`;
};

// context data
export const VIEWS_LIST: ChartDataType[] = [
  {
    key: "week",
    i18n_title: "common.week",
    data: {
      startDate: new Date(),
      currentDate: new Date(),
      endDate: new Date(),
      approxFilterRange: 4, // it will preview week dates with weekends highlighted with 1 week limitations ex: title (Wed 1, Thu 2, Fri 3)
      dayWidth: 60,
    },
  },
  {
    key: "month",
    i18n_title: "common.month",
    data: {
      startDate: new Date(),
      currentDate: new Date(),
      endDate: new Date(),
      approxFilterRange: 6, // it will preview monthly all dates with weekends highlighted with no limitations ex: title (1, 2, 3)
      dayWidth: 20,
    },
  },
  {
    key: "quarter",
    i18n_title: "common.quarter",
    data: {
      startDate: new Date(),
      currentDate: new Date(),
      endDate: new Date(),
      approxFilterRange: 24, // it will preview week starting dates all months data and there is 3 months limitation for preview ex: title (2, 9, 16, 23, 30)
      dayWidth: 5,
    },
  },
];

export const currentViewDataWithView = (view: TGanttViews = "month") =>
  VIEWS_LIST.find((_viewData) => _viewData.key === view);
