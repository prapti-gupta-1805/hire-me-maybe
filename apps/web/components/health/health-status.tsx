"use client";

import { useHealth } from "@/lib/api/hooks";
import { API_URL } from "@/lib/api/client";
import { cn } from "@/lib/utils";

type Check = "ok" | "error" | "unknown";

function Row({ label, value }: { label: string; value: Check }) {
  return (
    <li className="flex items-center justify-between gap-8 py-2">
      <span className="text-sm">{label}</span>
      <span
        className={cn(
          "inline-flex items-center gap-2 font-mono text-xs",
          value === "ok" && "text-emerald-700 dark:text-emerald-400",
          value === "error" && "text-red-700 dark:text-red-400",
          value === "unknown" && "text-muted-foreground",
        )}
      >
        <span
          aria-hidden
          className={cn(
            "size-2 rounded-full",
            value === "ok" && "bg-emerald-600",
            value === "error" && "bg-red-600",
            value === "unknown" && "bg-muted-foreground/40",
          )}
        />
        {value}
      </span>
    </li>
  );
}

export function HealthStatus() {
  const { data, isPending, isError } = useHealth();
  const api: Check = isPending ? "unknown" : isError ? "error" : "ok";

  return (
    <section className="w-full max-w-sm rounded-xl border p-5">
      <h2 className="text-sm font-medium">System status</h2>
      <p className="text-muted-foreground mt-1 font-mono text-xs">{API_URL}/healthz</p>
      <ul className="mt-3 divide-y">
        <Row label="API" value={api} />
        <Row label="Postgres" value={data?.checks.database ?? "unknown"} />
        <Row label="Redis" value={data?.checks.redis ?? "unknown"} />
      </ul>
    </section>
  );
}
