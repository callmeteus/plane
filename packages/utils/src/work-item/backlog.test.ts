/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import type { IState, TStateGroups } from "@plane/types";
import { EIssuesStoreType } from "@plane/types";
import {
  getBacklogScopeDefaultStateId,
  getBacklogScopeFilterParams,
  getBacklogScopeForStoreType,
  getBacklogScopeStateGroups,
  getBacklogScopeStateId,
  isProjectBacklogEnabled,
  isStateGroupInBacklogScope,
} from "./backlog";

const state = (id: string, group: TStateGroups, sequence: number, isDefault = false): IState => ({
  id,
  group,
  sequence,
  default: isDefault,
  color: "#000000",
  description: "",
  name: id,
  project_id: "project",
  workspace_id: "workspace",
  order: 0,
});

// listed out of order on purpose: the helpers sort by group and sequence
const STATES = [
  state("done", "completed", 5000),
  state("doing", "started", 4000),
  state("todo", "unstarted", 3000),
  state("ideas", "backlog", 2000),
  state("backlog", "backlog", 1000, true),
  state("ready", "unstarted", 2500),
];

describe("isProjectBacklogEnabled", () => {
  it("follows the project's backlog_view", () => {
    expect(isProjectBacklogEnabled({ backlog_view: true })).toBe(true);
    expect(isProjectBacklogEnabled({ backlog_view: false })).toBe(false);
  });

  it("is off when the project or the field is missing", () => {
    expect(isProjectBacklogEnabled(undefined)).toBe(false);
    expect(isProjectBacklogEnabled(null)).toBe(false);
    expect(isProjectBacklogEnabled({})).toBe(false);
  });
});

describe("getBacklogScopeForStoreType", () => {
  it("scopes the Backlog page to the backlog, even with the view off", () => {
    expect(getBacklogScopeForStoreType(EIssuesStoreType.BACKLOG, { backlog_view: true })).toBe("backlog");
    expect(getBacklogScopeForStoreType(EIssuesStoreType.BACKLOG, { backlog_view: false })).toBe("backlog");
  });

  it("scopes the work items list only while the backlog view is on", () => {
    expect(getBacklogScopeForStoreType(EIssuesStoreType.PROJECT, { backlog_view: true })).toBe("work_items");
    expect(getBacklogScopeForStoreType(EIssuesStoreType.PROJECT, { backlog_view: false })).toBeUndefined();
    expect(getBacklogScopeForStoreType(EIssuesStoreType.PROJECT, undefined)).toBeUndefined();
  });

  it("leaves every other list unscoped", () => {
    for (const storeType of [
      EIssuesStoreType.CYCLE,
      EIssuesStoreType.MODULE,
      EIssuesStoreType.PROJECT_VIEW,
      EIssuesStoreType.ARCHIVED,
      EIssuesStoreType.GLOBAL,
      EIssuesStoreType.PROFILE,
      EIssuesStoreType.EPIC,
    ]) {
      expect(getBacklogScopeForStoreType(storeType, { backlog_view: true })).toBeUndefined();
    }
    expect(getBacklogScopeForStoreType(undefined, { backlog_view: true })).toBeUndefined();
  });
});

describe("getBacklogScopeStateGroups / isStateGroupInBacklogScope", () => {
  it("splits the state groups between the backlog and the work items list", () => {
    expect(getBacklogScopeStateGroups("backlog")).toEqual(["backlog"]);
    expect(getBacklogScopeStateGroups("work_items")).toEqual(["unstarted", "started", "completed", "cancelled"]);
  });

  it("checks a group against the scope", () => {
    expect(isStateGroupInBacklogScope("backlog", "backlog")).toBe(true);
    expect(isStateGroupInBacklogScope("started", "backlog")).toBe(false);
    expect(isStateGroupInBacklogScope("backlog", "work_items")).toBe(false);
    expect(isStateGroupInBacklogScope("completed", "work_items")).toBe(true);
  });

  it("keeps everything for unscoped lists and unknown groups", () => {
    expect(isStateGroupInBacklogScope("backlog", undefined)).toBe(true);
    expect(isStateGroupInBacklogScope(undefined, "backlog")).toBe(true);
  });
});

describe("getBacklogScopeFilterParams", () => {
  it("excludes the backlog from the work items list", () => {
    expect(getBacklogScopeFilterParams("work_items")).toEqual({ exclude_state_group: "backlog" });
  });

  it("excludes every other group from the Backlog page", () => {
    expect(getBacklogScopeFilterParams("backlog")).toEqual({
      exclude_state_group: "unstarted,started,completed,cancelled",
    });
  });

  it("adds nothing to unscoped lists", () => {
    expect(getBacklogScopeFilterParams(undefined)).toEqual({});
  });
});

describe("getBacklogScopeDefaultStateId", () => {
  it("uses the project's default state when it belongs in the scope", () => {
    expect(getBacklogScopeDefaultStateId(STATES, "backlog")).toBe("backlog");
  });

  it("falls back to the first unstarted state for the work items list", () => {
    expect(getBacklogScopeDefaultStateId(STATES, "work_items")).toBe("ready");
  });

  it("uses the first backlog state when the default state is outside the backlog", () => {
    const states = STATES.map((item) => ({ ...item, default: item.id === "todo" }));
    // "backlog" comes before "ideas" by sequence
    expect(getBacklogScopeDefaultStateId(states, "backlog")).toBe("backlog");
    expect(getBacklogScopeDefaultStateId(states, "work_items")).toBe("todo");
  });

  it("falls back to the first state of the scope without unstarted states", () => {
    const states = [state("doing", "started", 2000), state("review", "started", 1000), state("idea", "backlog", 1)];
    expect(getBacklogScopeDefaultStateId(states, "work_items")).toBe("review");
  });

  it("has no state when the scope has none", () => {
    expect(getBacklogScopeDefaultStateId([state("todo", "unstarted", 1, true)], "backlog")).toBeUndefined();
    expect(getBacklogScopeDefaultStateId(undefined, "backlog")).toBeUndefined();
  });

  it("does not reorder the given states", () => {
    const states = [...STATES];
    getBacklogScopeDefaultStateId(states, "work_items");
    expect(states).toEqual(STATES);
  });
});

describe("getBacklogScopeStateId", () => {
  it("keeps a state that belongs in the scope", () => {
    expect(getBacklogScopeStateId("ideas", STATES, "backlog")).toBe("ideas");
    expect(getBacklogScopeStateId("doing", STATES, "work_items")).toBe("doing");
  });

  it("swaps a missing or out-of-scope state for the scope's default", () => {
    expect(getBacklogScopeStateId(undefined, STATES, "backlog")).toBe("backlog");
    expect(getBacklogScopeStateId("todo", STATES, "backlog")).toBe("backlog");
    expect(getBacklogScopeStateId(null, STATES, "work_items")).toBe("ready");
    expect(getBacklogScopeStateId("ideas", STATES, "work_items")).toBe("ready");
  });

  it("leaves the state alone for unscoped lists or without loaded states", () => {
    expect(getBacklogScopeStateId("todo", STATES, undefined)).toBe("todo");
    expect(getBacklogScopeStateId(undefined, STATES, undefined)).toBeUndefined();
    expect(getBacklogScopeStateId("todo", undefined, "backlog")).toBe("todo");
  });
});
