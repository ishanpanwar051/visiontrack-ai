import { useEffect, useState } from "react";
import { Download, FileBarChart2, FileSpreadsheet } from "lucide-react";
import { api, apiUrl } from "@/services/api";
import type { ReportSummary } from "@/types/api";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Select,
} from "@/components/ui/primitives";

export function ReportsPage() {
  const [period, setPeriod] = useState<"daily" | "weekly" | "monthly">("daily");
  const [summary, setSummary] = useState<ReportSummary | null>(null);

  useEffect(() => {
    api.reportSummary(period).then(setSummary).catch(() => {});
  }, [period]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">Reports</h1>
          <p className="text-xs text-muted">
            Generate daily, weekly, and monthly PDF & CSV reports from actual stored analytics.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Select className="w-36" value={period} onChange={(e) => setPeriod(e.target.value as "daily" | "weekly" | "monthly")}>
            <option value="daily">Daily (24h)</option>
            <option value="weekly">Weekly (7d)</option>
            <option value="monthly">Monthly (30d)</option>
          </Select>

          <a
            href={apiUrl(`/api/reports/export/csv?period=${period}`)}
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-border-strong px-3 text-xs hover:bg-surface-raised"
          >
            <FileSpreadsheet className="h-3.5 w-3.5" /> Export CSV
          </a>

          <a
            href={apiUrl(`/api/reports/export/pdf?period=${period}`)}
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-accent px-3 text-xs font-semibold text-slate-950 hover:bg-sky-300"
          >
            <Download className="h-3.5 w-3.5" /> Export PDF
          </a>
        </div>
      </div>

      {!summary ? null : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Card><CardContent className="p-3"><p className="text-[11px] text-muted">Sessions</p><p className="font-mono text-2xl font-semibold">{summary.sessions_count}</p></CardContent></Card>
            <Card><CardContent className="p-3"><p className="text-[11px] text-muted">Total Objects</p><p className="font-mono text-2xl font-semibold">{summary.total_objects}</p></CardContent></Card>
            <Card><CardContent className="p-3"><p className="text-[11px] text-muted">People / Vehicles</p><p className="font-mono text-2xl font-semibold">{summary.total_people} / {summary.total_vehicles}</p></CardContent></Card>
            <Card><CardContent className="p-3"><p className="text-[11px] text-muted">Alerts / Live Hours</p><p className="font-mono text-2xl font-semibold">{summary.total_alerts} / {summary.live_session_uptime_hours}h</p></CardContent></Card>
          </div>

          <Card>
            <CardHeader><CardTitle>Object Breakdown ({summary.period})</CardTitle></CardHeader>
            <CardContent>
              {Object.keys(summary.by_class).length === 0 ? (
                <EmptyState icon={FileBarChart2} title="No data in selected window" description="Run live camera sessions or video analysis to populate analytical reports." />
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border text-[11px] uppercase text-muted">
                    <tr>
                      <th className="py-2 pr-3">Class</th>
                      <th className="py-2 pr-3">Total</th>
                      <th className="py-2 pr-3">Entry</th>
                      <th className="py-2">Exit</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border font-mono">
                    {Object.entries(summary.by_class).map(([cls, vals]) => (
                      <tr key={cls}>
                        <td className="py-2 pr-3 font-sans capitalize">{cls}</td>
                        <td className="py-2 pr-3">{vals.total}</td>
                        <td className="py-2 pr-3 text-emerald-300">{vals.entry}</td>
                        <td className="py-2 text-amber-300">{vals.exit}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <p className="mt-4 text-[11px] text-muted">{summary.note}</p>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
