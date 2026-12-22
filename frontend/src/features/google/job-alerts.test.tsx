import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import type { AlertPreview, GoogleStatus } from "./api";

const api = vi.hoisted(() => ({ status: vi.fn(), alertsPreview: vi.fn(), alertsImport: vi.fn() }));
vi.mock("./api", () => ({ googleApi: api }));
const nav = vi.hoisted(() => ({ navigate: vi.fn() }));
vi.mock("@/lib/router", () => ({ navigate: nav.navigate, Link: ({ to, children }: { to: string; children: React.ReactNode }) => <a href={to}>{children}</a> }));
vi.mock("@/lib/toast", () => ({ notify: vi.fn() }));

import { GmailAlertsCard, tickedRefs } from "./job-alerts";

const status = (over: Partial<GoogleStatus> = {}): GoogleStatus => ({ available: true, connected: true, email: "me@gmail.example", connected_at: null, calendar_sync: false, problem: "", message: "", ...over });
const row = (index: number, over: object = {}) => ({ index, ref: `ref${index}`, title: `Job ${index}`, company: "Acme", location: "Berlin", salary: "", url: `https://x.example/${index}`, problems: [], duplicate: null, importable: true, ...over });
const found = (rows = [row(0), row(1), row(2, { importable: false, duplicate: { role: "Job 2", company: "Acme", status: "Saved" } })]): AlertPreview =>
  ({ preview: true, found: rows.length, will_add: 2, rows, problems: ["Read 1 LinkedIn alert email from the last 14 days."], emails: 1 }) as unknown as AlertPreview;

function card() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <GmailAlertsCard />
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("From your Gmail: LinkedIn job alerts", () => {
  it("is not shown at all while the site has no Google set up", async () => {
    api.status.mockResolvedValue(status({ available: false, connected: false }));
    card();
    await waitFor(() => expect(api.status).toHaveBeenCalled());
    expect(screen.queryByRole("region")).toBeNull();
  });

  it("points to Connections, and reads nothing, when the account is not connected", async () => {
    api.status.mockResolvedValue(status({ connected: false }));
    card();
    expect((await screen.findByRole("link", { name: "Connect your Google account" })).getAttribute("href")).toBe("/profile/connections");
    expect(screen.queryByRole("button", { name: /Look for LinkedIn alerts/ })).toBeNull();
    expect(api.alertsPreview).not.toHaveBeenCalled();
  });

  it("reads the mailbox only when the button is pressed, and adds nothing until Add is pressed", async () => {
    api.status.mockResolvedValue(status());
    api.alertsPreview.mockResolvedValue(found());
    card();
    expect(api.alertsPreview).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByRole("button", { name: "Look for LinkedIn alerts in my Gmail" }));
    expect(await screen.findByText("Job 0")).toBeTruthy();
    expect(api.alertsPreview).toHaveBeenCalledOnce();
    expect(api.alertsImport).not.toHaveBeenCalled();
    expect(screen.getByText("Read 1 LinkedIn alert email from the last 14 days.")).toBeTruthy();
  });

  it("ticks new jobs, leaves already-tracked ones unticked, and sends the rows' refs when added", async () => {
    api.status.mockResolvedValue(status());
    api.alertsPreview.mockResolvedValue(found());
    api.alertsImport.mockResolvedValue({ preview: false, added: 1, skipped_count: 0, skipped: [], stopped: "", found: 3, problems: [] });
    card();
    fireEvent.click(await screen.findByRole("button", { name: /Look for LinkedIn alerts/ }));
    await screen.findByText("Job 0");
    expect((screen.getByRole("checkbox", { name: "Add Job 2" }) as HTMLInputElement).checked).toBe(false);
    fireEvent.click(screen.getByRole("checkbox", { name: "Add Job 1" })); // untick one
    fireEvent.click(screen.getByRole("button", { name: "Add selected (1)" }));
    await waitFor(() => expect(api.alertsImport).toHaveBeenCalledWith(["ref0"]));
    await waitFor(() => expect(nav.navigate).toHaveBeenCalledWith("/"));
  });

  it("says what went wrong in plain words and adds nothing", async () => {
    api.status.mockResolvedValue(status());
    api.alertsPreview.mockRejectedValue(new ApiError("Reconnect your Google account.", 400));
    card();
    fireEvent.click(await screen.findByRole("button", { name: /Look for LinkedIn alerts/ }));
    expect(await screen.findByText(/Reconnect your Google account/)).toBeTruthy();
    expect(api.alertsImport).not.toHaveBeenCalled();
  });

  it("tickedRefs follows the unticked set", () => {
    expect(tickedRefs(found(), new Set([1, 2]))).toEqual(["ref0"]);
  });
});
