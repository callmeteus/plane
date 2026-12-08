/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TCalendarLayouts } from "@plane/types";
import { EStartOfTheWeek } from "@plane/types";

export const MONTHS_LIST: {
  [monthNumber: number]: {
    i18n_short_title: string;
    i18n_title: string;
  };
} = {
  1: {
    i18n_short_title: "calendar.months_short.jan",
    i18n_title: "calendar.months.january",
  },
  2: {
    i18n_short_title: "calendar.months_short.feb",
    i18n_title: "calendar.months.february",
  },
  3: {
    i18n_short_title: "calendar.months_short.mar",
    i18n_title: "calendar.months.march",
  },
  4: {
    i18n_short_title: "calendar.months_short.apr",
    i18n_title: "calendar.months.april",
  },
  5: {
    i18n_short_title: "calendar.months_short.may",
    i18n_title: "calendar.months.may",
  },
  6: {
    i18n_short_title: "calendar.months_short.jun",
    i18n_title: "calendar.months.june",
  },
  7: {
    i18n_short_title: "calendar.months_short.jul",
    i18n_title: "calendar.months.july",
  },
  8: {
    i18n_short_title: "calendar.months_short.aug",
    i18n_title: "calendar.months.august",
  },
  9: {
    i18n_short_title: "calendar.months_short.sep",
    i18n_title: "calendar.months.september",
  },
  10: {
    i18n_short_title: "calendar.months_short.oct",
    i18n_title: "calendar.months.october",
  },
  11: {
    i18n_short_title: "calendar.months_short.nov",
    i18n_title: "calendar.months.november",
  },
  12: {
    i18n_short_title: "calendar.months_short.dec",
    i18n_title: "calendar.months.december",
  },
};

export const DAYS_LIST: {
  [dayIndex: number]: {
    i18n_short_title: string;
    i18n_title: string;
    value: EStartOfTheWeek;
  };
} = {
  1: {
    i18n_short_title: "calendar.days_short.sun",
    i18n_title: "calendar.days.sunday",
    value: EStartOfTheWeek.SUNDAY,
  },
  2: {
    i18n_short_title: "calendar.days_short.mon",
    i18n_title: "calendar.days.monday",
    value: EStartOfTheWeek.MONDAY,
  },
  3: {
    i18n_short_title: "calendar.days_short.tue",
    i18n_title: "calendar.days.tuesday",
    value: EStartOfTheWeek.TUESDAY,
  },
  4: {
    i18n_short_title: "calendar.days_short.wed",
    i18n_title: "calendar.days.wednesday",
    value: EStartOfTheWeek.WEDNESDAY,
  },
  5: {
    i18n_short_title: "calendar.days_short.thu",
    i18n_title: "calendar.days.thursday",
    value: EStartOfTheWeek.THURSDAY,
  },
  6: {
    i18n_short_title: "calendar.days_short.fri",
    i18n_title: "calendar.days.friday",
    value: EStartOfTheWeek.FRIDAY,
  },
  7: {
    i18n_short_title: "calendar.days_short.sat",
    i18n_title: "calendar.days.saturday",
    value: EStartOfTheWeek.SATURDAY,
  },
};

export const CALENDAR_LAYOUTS: {
  [layout in TCalendarLayouts]: {
    key: TCalendarLayouts;
    title: string;
  };
} = {
  month: {
    key: "month",
    title: "Month layout",
  },
  week: {
    key: "week",
    title: "Week layout",
  },
};
