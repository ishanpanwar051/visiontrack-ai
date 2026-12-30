import { expect, test } from "@playwright/test";

const ROUTES = [
  { label: "Overview", heading: "Overview Dashboard" },
  { label: "Live Monitoring", heading: "Live Monitoring" },
  { label: "Object Detection", heading: "Object Detection" },
  { label: "Object Tracking", heading: "Object Tracking" },
  { label: "Traffic Analytics", heading: "Traffic Analytics" },
  { label: "Crowd Analytics", heading: "Crowd Analytics" },
  { label: "Zone Monitoring", heading: "Zone Monitoring" },
  { label: "Video Analysis", heading: "Video Analysis" },
  { label: "Camera Management", heading: "Camera Management" },
  { label: "Alerts", heading: "Alerts" },
  { label: "Model Management", heading: "Model Management" },
  { label: "Reports", heading: "Reports" },
  { label: "Settings", heading: "Settings & Privacy" },
];

test("navigates all 13 sidebar pages with zero console errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (msg) => {
    if (msg.type() === "error" && !msg.text().includes("WebSocket")) {
      errors.push(msg.text());
    }
  });

  await page.goto("/");
  for (const r of ROUTES) {
    await page.getByRole("link", { name: r.label, exact: true }).click();
    await expect(page.getByRole("heading", { name: new RegExp(r.heading, "i") })).toBeVisible();
  }
  expect(errors).toEqual([]);
});

test("video analysis rejects unsupported extension client-side", async ({ page }) => {
  await page.goto("/videos");
  const input = page.locator('input[type="file"]');
  await input.setInputFiles({
    name: "notes.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("not a video"),
  });
  await expect(page.getByText(/Unsupported file type/i)).toBeVisible();
});
