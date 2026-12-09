/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import { useRouter, useSearchParams } from "next/navigation";
import useSWR from "swr";
// plane internal packages
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import { Icon } from "@makeplane/propel/components/icon";
import { InputField } from "@makeplane/propel/components/input-field";
import { RadioGroupField, RadioGroupFieldOption } from "@makeplane/propel/components/radio-group-field";
import { NewTabOutline } from "@makeplane/propel/icons";
import { WEB_BASE_URL } from "@plane/constants";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Skeleton } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import type { TInstanceGithubAppManifestResponse, TInstanceGithubAppTarget } from "@plane/types";
// hooks
import { useInstance } from "@/hooks/store";

// GitHub limits app names to 34 characters
const APP_NAME_MAX_LENGTH = 34;
const GITHUB_LOGIN_REGEX = /^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$/;

const errorMessage = (error: unknown, fallback: string) => (error as { error?: string } | undefined)?.error ?? fallback;

// GitHub delivers events here. The manifest registers it with the app, so nothing is set up by hand on GitHub.
const getWebhookURL = (): string => {
  let origin = typeof window !== "undefined" ? window.location.origin : "";
  try {
    if (WEB_BASE_URL) origin = new URL(WEB_BASE_URL).origin;
  } catch {
    // keep the current origin
  }
  return `${origin}/api/github/webhook/`;
};

function GithubAppDetail(props: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <div className="text-caption-sm-medium text-tertiary uppercase">{props.label}</div>
      <div className="text-body-sm-regular break-all text-primary">{props.children}</div>
    </div>
  );
}

export const GithubAppSection = observer(function GithubAppSection() {
  // store
  const { githubApp, fetchGithubApp, createGithubAppManifest, completeGithubApp, disconnectGithubApp } = useInstance();
  // router
  const router = useRouter();
  const searchParams = useSearchParams();
  const code = searchParams.get("code");
  const state = searchParams.get("state");
  // states
  const [target, setTarget] = useState<TInstanceGithubAppTarget>("user");
  const [organization, setOrganization] = useState("");
  const [name, setName] = useState("");
  const [isPublic, setIsPublic] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [isCompleting, setIsCompleting] = useState(Boolean(code && state));
  const [error, setError] = useState<string | undefined>(undefined);
  const [isDisconnectOpen, setIsDisconnectOpen] = useState(false);
  const [isDisconnecting, setIsDisconnecting] = useState(false);
  const [manifestRequest, setManifestRequest] = useState<TInstanceGithubAppManifestResponse | undefined>(undefined);
  // refs
  const manifestFormRef = useRef<HTMLFormElement>(null);
  const hasCompletedRef = useRef(false);

  useSWR("INSTANCE_GITHUB_APP", () => fetchGithubApp());

  // GitHub redirects back here with ?code=...&state=... once the app is registered
  useEffect(() => {
    if (!code || !state || hasCompletedRef.current) return;
    hasCompletedRef.current = true;
    const complete = async () => {
      try {
        await completeGithubApp({ code, state });
        setToast({
          type: "success",
          title: "GitHub App connected",
          message: "Plane stored the app's credentials. You can now turn on Log in with GitHub.",
        });
      } catch (err) {
        setError(errorMessage(err, "Could not finish creating the GitHub App. Start again."));
      } finally {
        setIsCompleting(false);
        // drop the one-time code from the address bar
        router.replace("/external-applications/github");
      }
    };
    void complete();
  }, [code, state, completeGithubApp, router]);

  // The manifest flow is a real form POST to github.com, not a fetch
  useEffect(() => {
    if (manifestRequest) manifestFormRef.current?.submit();
  }, [manifestRequest]);

  const trimmedOrganization = organization.trim();
  const trimmedName = name.trim();
  const organizationError =
    target === "organization" && trimmedOrganization && !GITHUB_LOGIN_REGEX.test(trimmedOrganization)
      ? "Enter the organization's login, as in github.com/<login>."
      : undefined;
  const canCreate =
    !isCreating &&
    trimmedName.length <= APP_NAME_MAX_LENGTH &&
    (target === "user" || (Boolean(trimmedOrganization) && !organizationError));
  const defaultName = `Plane ${typeof window !== "undefined" ? window.location.host : ""}`
    .slice(0, APP_NAME_MAX_LENGTH)
    .trim();

  const handleCreate = async () => {
    setError(undefined);
    setIsCreating(true);
    try {
      const response = await createGithubAppManifest({
        target,
        organization: target === "organization" ? trimmedOrganization : undefined,
        name: trimmedName || undefined,
        public: isPublic,
      });
      setManifestRequest(response);
    } catch (err) {
      setError(errorMessage(err, "Could not prepare the GitHub App. Try again."));
      setIsCreating(false);
    }
  };

  const handleDisconnect = async () => {
    setIsDisconnecting(true);
    try {
      await disconnectGithubApp();
      setIsDisconnectOpen(false);
      setToast({
        type: "success",
        title: "GitHub App disconnected",
        message: "Remember to delete the app on GitHub.",
      });
    } catch (err) {
      setToast({ type: "error", title: "Error", message: errorMessage(err, "Could not disconnect the GitHub App.") });
    } finally {
      setIsDisconnecting(false);
    }
  };

  if (isCompleting || !githubApp)
    return (
      <div className="flex flex-col gap-3">
        {isCompleting && <div className="text-body-sm-regular text-secondary">Finishing the GitHub App setup…</div>}
        <Skeleton className="space-y-4">
          <Skeleton.Item height="40px" width="50%" />
          <Skeleton.Item height="40px" />
        </Skeleton>
      </div>
    );

  if (githubApp.is_configured)
    return (
      <div className="flex flex-col gap-4">
        <div className="grid grid-cols-1 gap-4 rounded-lg bg-layer-1 px-6 py-4 sm:grid-cols-3">
          <GithubAppDetail label="App">
            <a
              href={githubApp.html_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-accent-primary hover:underline"
            >
              {githubApp.slug}
              <Icon icon={NewTabOutline} />
            </a>
          </GithubAppDetail>
          <GithubAppDetail label="Owner">{githubApp.owner || "—"}</GithubAppDetail>
          <GithubAppDetail label="App ID">{githubApp.app_id}</GithubAppDetail>
          <div className="sm:col-span-3">
            <GithubAppDetail label="Webhook">
              <code className="text-body-xs-regular">{getWebhookURL()}</code>
              <span className="block text-body-xs-regular text-tertiary">
                Registered with the app and signed with a secret GitHub generated, which Plane keeps. Nothing to set up
                on GitHub.
              </span>
            </GithubAppDetail>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            onClick={() => setIsDisconnectOpen(true)}
            label="Disconnect"
          />
          <span className="text-body-xs-regular text-tertiary">
            Disconnecting only makes Plane forget the app. Delete the app itself in its settings on GitHub.
          </span>
        </div>
        <ConfirmDialog
          isOpen={isDisconnectOpen}
          handleClose={() => setIsDisconnectOpen(false)}
          handleSubmit={handleDisconnect}
          isSubmitting={isDisconnecting}
          title="Disconnect the GitHub App?"
          content={
            <>
              Plane will forget the app&apos;s credentials.
              {githubApp.login_uses_app && " Log in with GitHub uses this app, so it will be turned off."} The app stays
              on GitHub: delete it in its settings there.
            </>
          }
          primaryButtonText={{ default: "Disconnect", loading: "Disconnecting" }}
          secondaryButtonText="Cancel"
        />
      </div>
    );

  return (
    <div className="flex flex-col gap-5">
      {error && (
        <Banner
          placement="inline"
          variant="danger"
          description={error}
          dismissLabel="Dismiss error"
          onDismiss={() => setError(undefined)}
        />
      )}
      <div className="text-body-sm-regular text-secondary">
        Plane registers a GitHub App for this instance on your GitHub account or organization. It links branches,
        commits and pull requests to work items, and its credentials can power Log in with GitHub. Turn each one on
        under Features. The app comes with its webhook ({getWebhookURL()}) and webhook secret already set up, so there
        is nothing to configure on GitHub by hand.
      </div>
      <div className="flex max-w-xl flex-col gap-5">
        <RadioGroupField
          label="Owner"
          name="github-app-target"
          size="md"
          density="comfortable"
          value={target}
          onValueChange={(value) => setTarget(value as TInstanceGithubAppTarget)}
        >
          <RadioGroupFieldOption value="user" label="Personal account" description="Your own GitHub account." />
          <RadioGroupFieldOption
            value="organization"
            label="Organization"
            description="You must be an owner of the organization."
          />
        </RadioGroupField>
        {target === "organization" && (
          <InputField
            size="lg"
            orientation="vertical"
            id="github-app-organization"
            name="github-app-organization"
            label="Organization login"
            required
            value={organization}
            onChange={(e) => setOrganization(e.target.value)}
            placeholder="acme"
            error={organizationError}
          />
        )}
        <InputField
          size="lg"
          orientation="vertical"
          id="github-app-name"
          name="github-app-name"
          label="App name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={defaultName}
          hint={`Must be unique on GitHub, at most ${APP_NAME_MAX_LENGTH} characters. Leave empty for "${defaultName}".`}
          error={trimmedName.length > APP_NAME_MAX_LENGTH ? `At most ${APP_NAME_MAX_LENGTH} characters.` : undefined}
        />
        <CheckboxField
          name="github-app-public"
          size="md"
          label="Public app"
          description="A private app can only be installed on its owner, and only the owner (or the owning organization's members) can log in with it. Make it public if other people log in with GitHub."
          checked={isPublic}
          onCheckedChange={(checked) => setIsPublic(Boolean(checked))}
        />
        <div>
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            onClick={() => void handleCreate()}
            loading={isCreating}
            disabled={!canCreate}
            label={isCreating ? "Opening GitHub" : "Create GitHub App"}
          />
        </div>
      </div>
      {manifestRequest && (
        <form ref={manifestFormRef} method="post" action={manifestRequest.url} className="hidden">
          <input type="hidden" name="manifest" value={JSON.stringify(manifestRequest.manifest)} />
        </form>
      )}
    </div>
  );
});
