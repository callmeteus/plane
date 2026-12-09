/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane internal packages
import { setPromiseToast, setToast } from "@plane/blocks/toast";
import type { TInstanceConfigurationKeys } from "@plane/types";
// helpers
import { canDisableAuthMethod } from "@/helpers/authentication";
// hooks
import { useAuthenticationModes } from "@/hooks/oauth";
import { useInstance } from "@/hooks/store";

const noop = () => {};

/**
 * Saves one on/off instance setting right away (the feature switches of the external application pages).
 * Turning off a login method is refused when it is the last one enabled, like on the Authentication page.
 */
export function useInstanceConfigToggle() {
  // store
  const { formattedConfig, updateInstanceConfigurations } = useInstance();
  // state
  const [isSubmitting, setIsSubmitting] = useState(false);
  // only the config keys of the login methods are read here
  const authenticationModes = useAuthenticationModes({ disabled: false, updateConfig: noop, resolvedTheme: undefined });

  const setConfig = async (key: TInstanceConfigurationKeys, isOn: boolean, featureName: string) => {
    const value = isOn ? "1" : "0";
    const isLoginMethod = authenticationModes.some((method) => method.enabledConfigKey === key);
    if (!isOn && isLoginMethod && !canDisableAuthMethod(key, authenticationModes, formattedConfig)) {
      setToast({
        type: "error",
        title: "Cannot disable authentication",
        message:
          "At least one authentication method must remain enabled. Please enable another method before disabling this one.",
      });
      return;
    }

    setIsSubmitting(true);
    const updateConfigPromise = updateInstanceConfigurations({ [key]: value });
    setPromiseToast(updateConfigPromise, {
      loading: "Saving configuration",
      success: {
        title: "Configuration saved",
        message: () => `${featureName} is now ${isOn ? "on" : "off"}.`,
      },
      error: {
        title: "Error",
        message: () => "Failed to save configuration",
      },
    });
    try {
      await updateConfigPromise;
    } catch (err) {
      console.error(err);
    } finally {
      setIsSubmitting(false);
    }
  };

  return { isSubmitting, setConfig };
}
