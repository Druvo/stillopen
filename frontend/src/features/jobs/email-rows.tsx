"use client";

import type { EmailRow } from "./api";
import { rowNotes } from "./importlogic";

/** The jobs found in an email, each with a tick box (`off` holds the rows left unticked). Shared by the paste-an-email and the Gmail import. */
export function EmailRowsTable({ rows, off, setOff, caption }: { rows: EmailRow[]; off: Set<number>; setOff: (update: (o: Set<number>) => Set<number>) => void; caption: string }) {
  return (
    <div className="mt-2 max-h-96 overflow-auto rounded-lg border border-border">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="sticky top-0 bg-surface-2">
          <tr>
            <th scope="col" className="px-2 py-1.5">
              Add
            </th>
            <th scope="col" className="px-2 py-1.5">
              Job
            </th>
            <th scope="col" className="px-2 py-1.5">
              Notes
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r) => (
            <tr key={r.index} data-testid="email-row">
              <td className="px-2 py-1.5 align-top">
                <input
                  type="checkbox"
                  aria-label={`Add ${r.title}`}
                  checked={!off.has(r.index)}
                  onChange={(e) =>
                    setOff((o) => {
                      const next = new Set(o);
                      if (e.target.checked) next.delete(r.index);
                      else next.add(r.index);
                      return next;
                    })
                  }
                />
              </td>
              <td className="px-2 py-1.5">
                <strong>{r.title}</strong>
                <div className="text-muted">{[r.company, r.location, r.salary].filter(Boolean).join(" · ") || "Company not found"}</div>
              </td>
              <td className="px-2 py-1.5 text-muted">
                {rowNotes(r).map((note) => (
                  <p key={note} className={r.duplicate && note.startsWith("You already") ? "font-medium text-warn" : undefined}>
                    {note}
                  </p>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
