/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React from "react";
import Link from "next/link";
import { EAuthModes } from "@plane/constants";
import { useTranslation } from "@plane/i18n";

interface TermsAndConditionsProps {
  authType?: EAuthModes;
}

// Constants for better maintainability
const LEGAL_LINKS = {
  termsOfService: "https://plane.so/legals/terms-and-conditions",
  privacyPolicy: "https://plane.so/legals/privacy-policy",
} as const;

// translation keys of the sentence that introduces the agreement, per auth mode
const MESSAGES = {
  [EAuthModes.SIGN_UP]: "auth.terms.by_creating_account",
  [EAuthModes.SIGN_IN]: "auth.terms.by_signing_in",
} as const;

// Reusable link component to reduce duplication
function LegalLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} className="text-secondary" target="_blank" rel="noopener noreferrer">
      <span className="text-body-xs-medium underline hover:cursor-pointer">{children}</span>
    </Link>
  );
}

export function TermsAndConditions({ authType = EAuthModes.SIGN_IN }: TermsAndConditionsProps) {
  // translation
  const { t } = useTranslation();
  // the translated sentence marks the Terms of Service with <0>…</0> and the Privacy Policy with <1>…</1>
  const agreement = t("auth.terms.agreement", { action: t(MESSAGES[authType]) });

  return (
    <div className="flex items-center justify-center">
      <p className="text-center text-body-xs-regular whitespace-pre-line text-tertiary">
        {agreement
          .split(/(<[01]>[^<]*<\/[01]>)/)
          .filter((part) => part !== "")
          .map((part) => {
            const match = part.match(/^<([01])>([^<]*)<\/[01]>$/);
            if (!match) return <React.Fragment key={`text-${part}`}>{part}</React.Fragment>;
            const href = match[1] === "0" ? LEGAL_LINKS.termsOfService : LEGAL_LINKS.privacyPolicy;
            return (
              <LegalLink key={`link-${match[1]}`} href={href}>
                {match[2]}
              </LegalLink>
            );
          })}
      </p>
    </div>
  );
}
