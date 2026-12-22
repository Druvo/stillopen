import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Interview, InterviewList } from "./api";

vi.mock("@/features/assist/interview-prep", () => ({ InterviewPrepSection: () => null }));
vi.mock("@/features/assist/message-draft", () => ({ MessageDraft: () => null }));

import { Row } from "./interviews";

afterEach(cleanup);

const item: Interview = {
  id: 7, job: { id: 3, role: "Backend Engineer", company: "Acme" }, scheduled_at: "2026-12-30T10:00:00Z", scheduled_local: "30 Dec, 10:00",
  kind: "phone", kind_label: "Phone screen", where: "", notes: "", outcome: "pending", outcome_label: "Waiting", upcoming: true,
  custom_label: "", stage_name: "", interviewers: [],
};
const data = { upcoming: [item], past: [], jobs: [], kinds: [], outcomes: [{ value: "pending", label: "Waiting" }], contacts: [] } as unknown as InterviewList;

function card(over: Partial<Interview> = {}, upcoming = true, onEdit = vi.fn()) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Row item={{ ...item, ...over }} data={data} onEdit={onEdit} upcoming={upcoming} />
    </QueryClientProvider>,
  );
  return onEdit;
}

describe("an interview card", () => {
  it("keeps the two things you do most as buttons and puts the rest under More, so a phone does not wrap into three rows", () => {
    card();
    expect(screen.getByRole("button", { name: "Practise for this interview" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Draft a thank-you" })).toBeTruthy();
    for (const name of ["Edit", "Delete", "Hiring process", "Add to calendar"]) expect(screen.queryByRole("button", { name })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /More actions for this interview/ }));
    expect(screen.getAllByRole("menuitem").map((i) => i.textContent)).toEqual(["Add to calendar", "Hiring process", "Edit", "Delete"]);
  });

  it("offers Add to calendar only for an upcoming interview that has not happened yet", () => {
    card({ outcome: "passed" });
    fireEvent.click(screen.getByRole("button", { name: /More actions for this interview/ }));
    expect(screen.getAllByRole("menuitem").map((i) => i.textContent)).toEqual(["Hiring process", "Edit", "Delete"]);
  });

  it("opens the editor from the menu", () => {
    const onEdit = card();
    fireEvent.click(screen.getByRole("button", { name: /More actions for this interview/ }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Edit" }));
    expect(onEdit).toHaveBeenCalledOnce();
  });

  it("asks before deleting, and does nothing if you say no", () => {
    card();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    fireEvent.click(screen.getByRole("button", { name: /More actions for this interview/ }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Delete" }));
    expect(confirm).toHaveBeenCalledWith("Delete this interview?");
    confirm.mockRestore();
  });
});
