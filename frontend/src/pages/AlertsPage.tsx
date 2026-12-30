import { useEffect, useState } from "react";
import { Bell, CheckCheck, Search } from "lucide-react";
import { api } from "@/services/api";
import { useWebSocket } from "@/hooks/useWebSocket";
import type { AlertItem } from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  Select,
} from "@/components/ui/primitives";
import { formatTime } from "@/lib/utils";

export function AlertsPage() {
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [search, setSearch] = useState("");

  const load = async () => {
    const list = await api.listAlerts({
      status: statusFilter || undefined,
      severity: severityFilter || undefined,
      alert_type: typeFilter || undefined,
      search: search.trim() || undefined,
      limit: 200,
    });
    setAlerts(list);
  };

  useEffect(() => {
    load().catch(() => {});
  }, [statusFilter, severityFilter, typeFilter, search]);

  useWebSocket<{ type: string; alert?: AlertItem }>("/ws/alerts", (msg) => {
    if (msg?.type === "alert" && msg.alert) {
      setAlerts((prev) => [msg.alert!, ...prev]);
    }
  });

  const updateStatus = async (id: number, status: AlertItem["status"]) => {
    const updated = await api.updateAlert(id, status);
    setAlerts((prev) => prev.map((a) => (a.id === id ? updated : a)));
  };

  const markAllRead = async () => {
    await api.markAllAlertsRead();
    load();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">Alerts</h1>
          <p className="text-xs text-muted">
            Real-time notifications for zone intrusions, overspeed vehicles, wrong-direction travel, crowd thresholds, and camera errors.
          </p>
        </div>
        <Button variant="outline" onClick={markAllRead}>
          <CheckCheck className="h-3.5 w-3.5" /> Mark All Read
        </Button>
      </div>

      <Card>
        <CardContent className="flex flex-wrap items-center gap-2 p-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted" />
            <Input className="pl-8" placeholder="Search description..." value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          <Select className="w-36" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All statuses</option>
            <option value="unread">Unread</option>
            <option value="read">Read</option>
            <option value="resolved">Resolved</option>
          </Select>
          <Select className="w-36" value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
            <option value="">All severities</option>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </Select>
          <Select className="w-44" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="">All types</option>
            <option value="zone_intrusion">Zone Intrusion</option>
            <option value="overspeed">Overspeed</option>
            <option value="wrong_direction">Wrong Direction</option>
            <option value="crowd_threshold">Crowd Threshold</option>
            <option value="camera_disconnect">Camera Disconnect</option>
            <option value="processing_error">Processing Error</option>
          </Select>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Alert Log ({alerts.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {alerts.length === 0 ? (
            <EmptyState
              icon={Bell}
              title="No matching alerts"
              description="Alerts generated during live camera monitoring or video processing will appear here in real time."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase text-muted">
                  <tr>
                    <th className="py-2 pr-3">ID</th>
                    <th className="py-2 pr-3">Type</th>
                    <th className="py-2 pr-3">Severity</th>
                    <th className="py-2 pr-3">Description</th>
                    <th className="py-2 pr-3">Track</th>
                    <th className="py-2 pr-3">Timestamp</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {alerts.map((al) => (
                    <tr key={al.id}>
                      <td className="py-2 pr-3 font-mono text-muted">#{al.id}</td>
                      <td className="py-2 pr-3 font-mono">{al.alert_type}</td>
                      <td className="py-2 pr-3">
                        <Badge variant={al.severity === "critical" || al.severity === "high" ? "danger" : al.severity === "medium" ? "warning" : "default"}>
                          {al.severity}
                        </Badge>
                      </td>
                      <td className="py-2 pr-3">{al.description}</td>
                      <td className="py-2 pr-3 font-mono">{al.tracking_id !== null ? `#${al.tracking_id}` : "—"}</td>
                      <td className="py-2 pr-3 font-mono text-muted">{formatTime(al.created_at)}</td>
                      <td className="py-2 pr-3">
                        <Badge variant={al.status === "resolved" ? "healthy" : al.status === "unread" ? "warning" : "default"}>
                          {al.status}
                        </Badge>
                      </td>
                      <td className="py-2 text-right space-x-1 whitespace-nowrap">
                        {al.status === "unread" ? (
                          <Button size="sm" variant="outline" onClick={() => updateStatus(al.id, "read")}>Mark Read</Button>
                        ) : null}
                        {al.status !== "resolved" ? (
                          <Button size="sm" variant="healthy" onClick={() => updateStatus(al.id, "resolved")}>Resolve</Button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
