import { HealthStatus } from "@/components/health/health-status";

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center gap-8 px-6">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">HireMeMaybe</h1>
        <p className="text-muted-foreground mt-2">
          Phase 0: the stack is up. Discover, Tracker and Profile come next.
        </p>
      </div>
      <HealthStatus />
    </main>
  );
}
