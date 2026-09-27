'use client';

import { LearningAgentDevtoolsBridge } from '@/lib/devtools/devtools-bridge';
import { LearningAgentDevtoolsPanel } from '@/lib/devtools/learning-agent-panel';
import { TanStackDevtools } from '@tanstack/react-devtools';
import { ReactQueryDevtoolsPanel } from '@tanstack/react-query-devtools';

/**
 * Mount the framework adapter once. Library (Query) and product panels register
 * through the plugin API. Vite `removeDevtoolsOnBuild` strips this in Vite
 * production builds; Next also gates via NODE_ENV in Providers.
 */
export function AppTanStackDevtools() {
  return (
    <>
      <LearningAgentDevtoolsBridge />
      <TanStackDevtools
        config={{
          position: 'bottom-right',
        }}
        eventBusConfig={{
          // Connect to the Vite plugin server bus for console piping / marketplace.
          connectToServerBus: true,
        }}
        plugins={[
          {
            name: 'TanStack Query',
            render: <ReactQueryDevtoolsPanel />,
          },
          {
            name: 'LearningAgent',
            render: <LearningAgentDevtoolsPanel />,
          },
        ]}
      />
    </>
  );
}
