/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId, useState } from "react";
import { observer } from "mobx-react";
// plane internal packages
import { Select, SelectContent, SelectItem, SelectList, SelectTrigger } from "@makeplane/propel/components/select";
import { setPromiseToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
// hooks
import { useInstance } from "@/hooks/store";

type TSignUpPolicy = "anyone" | "invite_or_oidc" | "invite_only";

/**
 * Who can create an account. Two instance keys back it: ENABLE_SIGNUP opens sign-up to anyone,
 * and OIDC_ALLOW_SIGNUP lets the OIDC provider create accounts while sign-up is otherwise invite only.
 */
export const SignUpPolicy = observer(function SignUpPolicy() {
  const labelId = useId();
  // store
  const { formattedConfig, updateInstanceConfigurations } = useInstance();
  // state
  const [isSubmitting, setIsSubmitting] = useState(false);
  // derived values
  const isOidcEnabled = formattedConfig?.IS_OIDC_ENABLED === "1";
  const oidcName = formattedConfig?.OIDC_PROVIDER_NAME?.trim() || "OIDC";
  const policy: TSignUpPolicy =
    formattedConfig?.ENABLE_SIGNUP === "1"
      ? "anyone"
      : isOidcEnabled && formattedConfig?.OIDC_ALLOW_SIGNUP !== "0"
        ? "invite_or_oidc"
        : "invite_only";

  const options: Record<TSignUpPolicy, string> = {
    anyone: "Anyone",
    invite_or_oidc: `Invited people and ${oidcName} sign-ins`,
    invite_only: "Invited people only",
  };
  const descriptions: Record<TSignUpPolicy, string> = {
    anyone: "Anyone who reaches this instance can create an account.",
    invite_or_oidc: `Only invited people can sign up with email. Signing in with ${oidcName} creates the account; the provider decides who gets in.`,
    invite_only: "Only people invited to a workspace can create an account, with any sign-in method.",
  };
  // without OIDC there is nothing to tell apart from "invite only"
  const availablePolicies = (Object.keys(options) as TSignUpPolicy[]).filter(
    (key) => key !== "invite_or_oidc" || isOidcEnabled
  );

  const handleChange = (value: TSignUpPolicy) => {
    if (value === policy) return;
    setIsSubmitting(true);
    const payload =
      value === "anyone"
        ? { ENABLE_SIGNUP: "1" }
        : { ENABLE_SIGNUP: "0", OIDC_ALLOW_SIGNUP: value === "invite_or_oidc" ? "1" : "0" };
    const updatePromise = updateInstanceConfigurations(payload);
    setPromiseToast(updatePromise, {
      loading: "Saving configuration",
      success: { title: "Success", message: () => `Sign-up is now: ${options[value].toLowerCase()}.` },
      error: { title: "Error", message: () => "Failed to save configuration" },
    });
    void updatePromise.catch((err) => console.error(err)).finally(() => setIsSubmitting(false));
  };

  return (
    <div className="flex w-full flex-col justify-between gap-3 rounded-lg border border-subtle bg-layer-2 px-4 py-3 md:flex-row md:items-center md:gap-8">
      <div className="min-w-0 grow">
        <div id={labelId} className="pb-1 text-body-sm-medium text-primary">
          Who can create an account
        </div>
        <div className="text-body-xs-regular leading-5 text-tertiary">{descriptions[policy]}</div>
      </div>
      <div className={cn("w-full shrink-0 md:w-72", { "opacity-70": isSubmitting })}>
        <Select
          items={options}
          value={policy}
          onValueChange={(value) => handleChange(value as TSignUpPolicy)}
          disabled={isSubmitting || !formattedConfig}
        >
          <SelectTrigger variant="secondary" size="lg" aria-labelledby={labelId} />
          <SelectContent>
            <SelectList>
              {availablePolicies.map((key) => (
                <SelectItem key={key} value={key} label={options[key]} size="lg" />
              ))}
            </SelectList>
          </SelectContent>
        </Select>
      </div>
    </div>
  );
});
