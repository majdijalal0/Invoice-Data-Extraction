import { useCallback, useEffect, useRef, useState } from "react";

import { getHealth, isAbortError } from "../lib/api";
import type { HealthResponse, ModelStatus } from "../types/api";

export type HealthState =
  | { status: "checking" }
  | { status: "ready"; modelStatus: ModelStatus }
  | { status: "unavailable" };

export interface HealthController {
  health: HealthState;
  /** Re-check the service and return the raw response, or null when unreachable. */
  refresh: () => Promise<HealthResponse | null>;
}

export function useHealth(): HealthController {
  const [health, setHealth] = useState<HealthState>({ status: "checking" });
  const mounted = useRef(true);

  const refresh = useCallback(async (): Promise<HealthResponse | null> => {
    setHealth({ status: "checking" });

    try {
      const data = await getHealth();
      if (mounted.current) {
        setHealth({ status: "ready", modelStatus: data.model_status });
      }
      return data;
    } catch (error) {
      if (!isAbortError(error) && mounted.current) {
        setHealth({ status: "unavailable" });
      }
      return null;
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    void refresh();

    return () => {
      mounted.current = false;
    };
  }, [refresh]);

  return { health, refresh };
}
