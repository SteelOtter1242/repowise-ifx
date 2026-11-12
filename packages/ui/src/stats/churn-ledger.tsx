import type { StatsChurn } from "@repowise-dev/types/stats";
import { formatNumber } from "../lib/format";

export function ChurnLedger({ data }: { data: StatsChurn }) {
  if (!data || (data.lines_added <= 0 && data.lines_deleted <= 0)) return null;

  const net = data.lines_added - data.lines_deleted;
  const netPct = data.lines_added > 0 ? (Math.max(0, net) / data.lines_added) * 100 : 0;

  const figures = [
    { label: "Lines added", value: data.lines_added, tone: "var(--color-text-primary)" },
    { label: "Lines deleted", value: data.lines_deleted, tone: "var(--color-text-secondary)" },
    { label: "Net historical line change", value: net, tone: "var(--color-text-primary)" },
  ];

  return (
    <section aria-label="Lifetime line churn" className="flex flex-col gap-3.5">
      <div
        className="flex h-11 overflow-hidden rounded-md border border-[var(--color-border-default)]"
        role="img"
        aria-label={`${formatNumber(data.lines_added)} historical line additions and ${formatNumber(
          data.lines_deleted,
        )} historical line deletions`}
      >
        <div
          className="relative shrink-0 bg-[var(--color-bg-elevated)]"
          style={{ width: `${netPct}%` }}
        >
          <span className="absolute inset-0 flex items-center truncate px-3 font-mono text-[10px] uppercase tracking-[0.06em] text-[var(--color-text-primary)]">
            {formatNumber(net)} net change
          </span>
        </div>
        <div
          className="relative flex-1 border-l border-[var(--color-border-default)]"
          style={{
            background:
              "repeating-linear-gradient(-45deg, var(--color-border-default) 0 6px, transparent 6px 12px)",
          }}
        >
          <span className="absolute inset-0 flex items-center truncate px-3 font-mono text-[10px] uppercase tracking-[0.06em] text-[var(--color-text-secondary)]">
            {formatNumber(data.lines_deleted)} deleted
          </span>
        </div>
      </div>

      <div className="flex flex-wrap gap-x-10 gap-y-3">
        {figures.map((f) => (
          <div key={f.label}>
            <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[var(--color-text-tertiary)]">
              {f.label}
            </p>
            <p
              className="text-[22px] font-semibold tabular-nums leading-tight"
              style={{ color: f.tone }}
            >
              {formatNumber(f.value)}
            </p>
          </div>
        ))}
      </div>

      <p className="text-[15px] text-[var(--color-text-primary)]">
        Historical Git diff line counts, not current non-comment lines of code.
      </p>
    </section>
  );
}
