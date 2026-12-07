/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useContext } from "react";
// context
import { StoreContext } from "@/lib/store-context";
import type { ITeamStore } from "@/store/team/team.store";

export const useTeam = (): ITeamStore => {
  const context = useContext(StoreContext);
  if (context === undefined) throw new Error("useTeam must be used within StoreProvider");
  return context.team;
};
