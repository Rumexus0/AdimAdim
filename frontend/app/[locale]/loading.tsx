import { StepSkeleton } from "@/components/Skeletons";

export default function Loading() {
  return (
    <div className="mx-auto max-w-4xl w-full px-4 sm:px-6 py-10 space-y-4">
      <div className="h-8 w-52 rounded-lg animate-pulse" style={{ backgroundColor: "var(--surface-muted)" }} />
      <StepSkeleton count={2} />
    </div>
  );
}
