import { BrowserRouter, Route, Routes } from "react-router-dom";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { OverviewPage } from "@/pages/OverviewPage";
import { LiveMonitoringPage } from "@/pages/LiveMonitoringPage";
import { ObjectDetectionPage } from "@/pages/ObjectDetectionPage";
import { ObjectTrackingPage } from "@/pages/ObjectTrackingPage";
import { TrafficAnalyticsPage } from "@/pages/TrafficAnalyticsPage";
import { CrowdAnalyticsPage } from "@/pages/CrowdAnalyticsPage";
import { ZoneMonitoringPage } from "@/pages/ZoneMonitoringPage";
import { VideoAnalysisPage } from "@/pages/VideoAnalysisPage";
import { CameraManagementPage } from "@/pages/CameraManagementPage";
import { AlertsPage } from "@/pages/AlertsPage";
import { ModelManagementPage } from "@/pages/ModelManagementPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { SettingsPage } from "@/pages/SettingsPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<DashboardLayout />}>
          <Route index element={<OverviewPage />} />
          <Route path="live" element={<LiveMonitoringPage />} />
          <Route path="detection" element={<ObjectDetectionPage />} />
          <Route path="tracking" element={<ObjectTrackingPage />} />
          <Route path="traffic" element={<TrafficAnalyticsPage />} />
          <Route path="crowd" element={<CrowdAnalyticsPage />} />
          <Route path="zones" element={<ZoneMonitoringPage />} />
          <Route path="videos" element={<VideoAnalysisPage />} />
          <Route path="cameras" element={<CameraManagementPage />} />
          <Route path="alerts" element={<AlertsPage />} />
          <Route path="models" element={<ModelManagementPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route path="settings" element={<SettingsPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
