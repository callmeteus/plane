/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** "A", "A and B", "A, B and C". */
export const formatList = (items: string[]): string =>
  items.length <= 1 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;

/**
 * The hint shown under a feature whose saved credentials are incomplete, or undefined when nothing is missing.
 * @param missing labels of the credentials that are not saved yet, e.g. ["Client secret"]
 */
export const formatRequirements = (missing: string[]): string | undefined =>
  missing.length > 0
    ? `Requires ${formatList(missing)}. Add ${missing.length > 1 ? "them" : "it"} under Credentials and save.`
    : undefined;
