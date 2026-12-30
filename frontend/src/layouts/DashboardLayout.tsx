import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  Bell,
  Camera,
  Car,
  Cpu,
  FileBarChart2,
  Film,
  LayoutDashboard,
  MapPin,
  Menu,
  Radio,
  ScanSearch,
  Settings,
  Users,
  X,
} from "lucide-react";
import { api, isBackendConfigured } from "@/services/api";
import { useWebSocket } from "@/hooks/useWebSocket";
import { cn } from "@/lib/utils";
import type { AlertItem, HealthInfo } from "@/types/api";
import { Badge } from "@/components/ui/primitives";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/live", label: "Live Monitoring", icon: Radio },
  { to: "/detection", label: "Object Detection", icon: ScanSearch },
  { to: "/tracking", label: "Object Tracking", icon: Activity },
  { to: "/traffic", label: "Traffic Analytics", icon: Car },
  { to: "/crowd", label: "Crowd Analytics", icon: Users },
  { to: "/zones", label: "Zone Monitoring", icon: MapPin },
  { to: "/videos", label: "Video Analysis", icon: Film },
  { to: "/cameras", label: "Camera Management", icon: Camera },
  { to: "/alerts", label: "Alerts", icon: Bell },
  { to: "/models", label: "Model Management", icon: Cpu },
  { to: "/reports", label: "Reports", icon: FileBarChart2 },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function DashboardLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [unreadCount, setUnreadCount] = useState(0);

  const { connected: wsConnected } = useWebSocket<{ type: string; alert?: AlertItem }>(
    "/ws/alerts",
    (msg) => {
      if (msg?.type === "alert") {
        setUnreadCount((c) => c + 1);
      }
    }
  );

  useEffect(() => {
    const isLocal =
      typeof window !== "undefined" &&
      (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");
    if (!isBackendConfigured && !isLocal) {
      setHealth(null);
      return;
    }
    let alive = true;
    const load = async () => {
      try {
        const [h, alerts] = await Promise.all([
          api.health(),
          api.listAlerts({ status: "unread", limit: 200 }),
        ]);
        if (!alive) return;
        setHealth(h);
        setUnreadCount(alerts.length);
      } catch {
        if (!alive) return;
        setHealth(null);
      }
    };
    load();
    const timer = window.setInterval(load, 15000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  return (
    <div className="flex h-screen overflow-hidden bg-canvas text-foreground">
      {sidebarOpen ? (
        <div
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      ) : null}

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-border bg-surface transition-transform lg:static lg:translate-x-0",
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-border px-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded bg-accent/15 text-accent border border-accent/30">
              <ScanSearch className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight tracking-tight">VisionTrack AI</p>
              <p className="text-[10px] font-mono text-muted">VIDEO ANALYTICS</p>
            </div>
          </div>
          <button
            className="text-muted hover:text-foreground lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "flex items-center justify-between rounded-md px-2.5 py-2 text-xs font-medium transition-colors",
                    isActive
                      ? "bg-accent/12 text-accent border border-accent/25"
                      : "text-muted hover:bg-surface-raised hover:text-foreground border border-transparent"
                  )
                }
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 shrink-0" />
                  {item.label}
                </span>
                {item.to === "/alerts" && unreadCount > 0 ? (
                  <span className="rounded bg-red-500/20 px-1.5 py-0.5 font-mono text-[10px] text-red-300 border border-red-500/30">
                    {unreadCount}
                  </span>
                ) : null}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-border px-4 py-3 text-[11px] text-muted space-y-1">
          <div className="flex items-center justify-between">
            <span>Device</span>
            <span className="font-mono text-foreground">{health?.device ?? "—"}</span>
          </div>
          <div className="flex items-center justify-between">
            <span>DB</span>
            <span className="font-mono text-foreground">{health?.database ?? "—"}</span>
          </div>
        </div>
      </aside>

      <div className="flex flex-1 flex-col overflow-hidden">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-surface px-4 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              className="text-muted hover:text-foreground lg:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-xs font-mono text-muted">
              {!isBackendConfigured &&
              typeof window !== "undefined" &&
              window.location.hostname !== "localhost" &&
              window.location.hostname !== "127.0.0.1"
                ? "Hosted Frontend Preview · YOLO11 backend runs locally / Docker"
                : health?.model_loaded
                ? `${health.model_name} ready`
                : health?.model_error
                ? "Model load error"
                : "Model unloaded / starting"}
            </span>
          </div>
          <div className="flex items-center gap-2.5">
            {!isBackendConfigured &&
            typeof window !== "undefined" &&
            window.location.hostname !== "localhost" &&
            window.location.hostname !== "127.0.0.1" ? (
              <Badge variant="accent">PREVIEW MODE</Badge>
            ) : (
              <>
                <Badge variant={health?.status === "ok" ? "healthy" : "danger"}>
                  API {health?.status === "ok" ? "ONLINE" : "OFFLINE"}
                </Badge>
                <Badge variant={wsConnected ? "accent" : "warning"}>
                  WS {wsConnected ? "LIVE" : "RETRY"}
                </Badge>
              </>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
