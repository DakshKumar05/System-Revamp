import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import App from "./App";
import { fetchScan, fetchDrivers, fetchHistory } from "./services/api";

jest.mock("./services/api");

const SCAN = {
  source: "system",
  platform: "Windows",
  apps: [
    { name: "Google Chrome", current: "120.0", latest: "153.0", publisher: "Google", source: "winget", status: "update-available", risk: "high", riskScore: 100 },
    { name: "7-Zip", current: "24.08", latest: "24.08", publisher: "Igor Pavlov", source: "winget", status: "up-to-date", risk: "low", riskScore: 8 },
  ],
  summary: { total: 2, outdated: 1, risk: { high: 1, medium: 0, low: 1, unknown: 0 } },
};

const DRIVERS = {
  supported: true,
  installedDrivers: [{ driver: "nvlddmkm", device: "NVIDIA GPU", class: "Display", vendor: "NVIDIA", version: "1.0", date: "2024-01-01", signed: true, inbox: false, ageDays: 400 }],
  problemDevices: [],
  staleDrivers: [],
  unsignedDrivers: [],
  staleAfterDays: 1460,
};

const HISTORY = {
  scans: [
    { scannedAt: "2026-09-10T10:00:00Z", total: 2, outdated: 2, hullScore: 72 },
    { scannedAt: "2026-09-11T10:00:00Z", total: 2, outdated: 1, hullScore: 86 },
  ],
};

beforeEach(() => {
  fetchScan.mockResolvedValue(SCAN);
  fetchDrivers.mockResolvedValue(DRIVERS);
  fetchHistory.mockResolvedValue(HISTORY);
});

test("renders the survey once the scan resolves", async () => {
  render(<App />);
  expect(await screen.findByText("Hull survey")).toBeInTheDocument();
  await waitFor(() => expect(screen.getByText("Items aboard")).toBeInTheDocument());
});

test("falls back to a clear notice when the API is unreachable", async () => {
  fetchScan.mockRejectedValue(new Error("offline"));
  fetchDrivers.mockRejectedValue(new Error("offline"));
  fetchHistory.mockRejectedValue(new Error("offline"));

  render(<App />);
  expect(await screen.findByText(/No contact with the Drydock API/i)).toBeInTheDocument();
});

test("remembers the theme choice and reflects it on the document", async () => {
  render(<App />);
  const toggle = await screen.findByRole("button", { name: /switch to .* watch/i });

  const before = document.documentElement.getAttribute("data-theme");
  fireEvent.click(toggle);
  const after = document.documentElement.getAttribute("data-theme");

  expect(after).not.toBe(before);
  expect(localStorage.getItem("drydock.theme")).toBe(after);
});
