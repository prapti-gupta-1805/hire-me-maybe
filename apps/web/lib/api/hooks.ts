import { useQuery } from "@tanstack/react-query";

import { api } from "./client";

export function useHealth() {
  return useQuery({
    queryKey: ["healthz"],
    queryFn: async () => {
      // 200 → data; 503 (a dependency is down) → error, with the same body shape.
      const { data, error } = await api.GET("/healthz");
      const body = data ?? error;
      if (!body) throw new Error("healthz returned no body");
      return body;
    },
    refetchInterval: 10_000,
    retry: 1,
  });
}
