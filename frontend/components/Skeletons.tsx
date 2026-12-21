"use client";

export function StepSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="card p-4 animate-pulse space-y-2.5">
          <div className="flex items-center gap-3">
            <div className="h-7 w-7 rounded-full" style={{ backgroundColor: "var(--surface-muted)" }} />
            <div className="h-4 w-48 rounded" style={{ backgroundColor: "var(--surface-muted)" }} />
          </div>
          <div className="h-3 w-full rounded" style={{ backgroundColor: "var(--surface-muted)" }} />
          <div className="h-10 w-3/4 rounded" style={{ backgroundColor: "var(--surface-muted)" }} />
        </div>
      ))}
    </div>
  );
}
