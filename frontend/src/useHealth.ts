import { useEffect, useState } from "react";
import { getHealth, type Health } from "./api";

const POLL_MS = 3000;

export type Connection =
  | { state: "connecting" }
  | { state: "online"; health: Health }
  | { state: "offline" };

/** Keeps checking the backend, so the page recovers by itself after a restart. */
export function useHealth(): Connection {
  const [connection, setConnection] = useState<Connection>({ state: "connecting" });

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;

    async function check() {
      try {
        const health = await getHealth(controller.signal);
        if (!controller.signal.aborted) setConnection({ state: "online", health });
      } catch {
        if (!controller.signal.aborted) setConnection({ state: "offline" });
      }
      if (!controller.signal.aborted) timer = window.setTimeout(check, POLL_MS);
    }

    check();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, []);

  return connection;
}
