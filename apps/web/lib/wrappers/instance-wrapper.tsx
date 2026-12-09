/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// components
import { LogoSpinner } from "@/components/common/logo-spinner";
import { InstanceNotReady, MaintenanceView } from "@/components/instance";
import { InstanceBrandingHead } from "@/components/instance/branding-head";
// hooks
import { useInstance } from "@/hooks/store/use-instance";

type TInstanceWrapper = {
  children: ReactNode;
};

const InstanceWrapper = observer(function InstanceWrapper(props: TInstanceWrapper) {
  const { children } = props;
  // store
  const { isLoading, instance, error, fetchInstanceInfo } = useInstance();

  const { isLoading: isInstanceSWRLoading, error: instanceSWRError } = useSWR(
    "INSTANCE_INFORMATION",
    async () => await fetchInstanceInfo(),
    { revalidateOnFocus: false }
  );

  let content: ReactNode = children;
  // loading state
  if ((isLoading || isInstanceSWRLoading) && !instance)
    content = (
      <div className="relative flex h-screen w-full items-center justify-center">
        <LogoSpinner />
      </div>
    );
  else if (instanceSWRError) content = <MaintenanceView />;
  // something went wrong while in the request: render the app anyway
  else if (error && error?.status === "error") content = children;
  // instance is not ready and setup is not done
  else if (instance?.is_setup_done === false) content = <InstanceNotReady />;

  return (
    <>
      <InstanceBrandingHead />
      {content}
    </>
  );
});

export default InstanceWrapper;
