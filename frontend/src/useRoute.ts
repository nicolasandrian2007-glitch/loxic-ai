import { useSyncExternalStore } from "react";

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

/** Whether the page about AI models is open. */
export const useAiPage = () => useSyncExternalStore(subscribe, () => window.location.hash === "#/ai");

/** The open project's id from "#/projects/3", or null on the project list. */
export function useProjectId(): number | null {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const match = hash.match(/^#\/projects\/(\d+)$/);
  return match ? Number(match[1]) : null;
}

export const projectLink = (id: number) => `#/projects/${id}`;
