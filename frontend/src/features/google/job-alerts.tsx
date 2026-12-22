"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, Notice } from "@/components/ui";
import { errorText } from "@/lib/api";
import { Link, navigate } from "@/lib/router";
import { notify } from "@/lib/toast";
import { EmailRowsTable } from "@/features/jobs/email-rows";
import { doneMessage, initiallyOff, previewHeadline } from "@/features/jobs/importlogic";
import { googleApi, type AlertPreview } from "./api";

/** The refs (the server's stable names) of the rows still ticked. */
export function tickedRefs(preview: AlertPreview, off: Set<number>): string[] {
  return preview.rows.filter((r) => !off.has(r.index)).map((r) => r.ref);
}

/**
 * "From your Gmail": reads the person's own recent LinkedIn job-alert emails, only when they press the button, and lists the jobs in them.
 * Nothing is added until they tick jobs and press Add. Shown only when the site has Google set up; if the person has not connected their
 * account yet it points to where they can.
 */
export function GmailAlertsCard() {
  const client = useQueryClient();
  const status = useQuery({ queryKey: ["google", "status"], queryFn: googleApi.status, staleTime: 30_000 });
  const [preview, setPreview] = useState<AlertPreview | null>(null);
  const [off, setOff] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!status.data?.available) return null;
  const connected = status.data.connected;

  async function look() {
    setBusy(true);
    setError("");
    try {
      const found = await googleApi.alertsPreview();
      setPreview(found);
      setOff(initiallyOff(found));
    } catch (e) {
      setPreview(null);
      setError(errorText(e, "We could not read your Gmail."));
    } finally {
      setBusy(false);
    }
  }

  async function add() {
    if (!preview) return;
    setBusy(true);
    setError("");
    try {
      const done = await googleApi.alertsImport(tickedRefs(preview, off));
      await Promise.all([client.invalidateQueries({ queryKey: ["dashboard"] }), client.invalidateQueries({ queryKey: ["stats"] })]);
      notify(doneMessage(done), done.stopped ? "info" : "success");
      navigate("/");
    } catch (e) {
      setError(errorText(e, "The import did not work. Nothing was added."));
      setBusy(false);
    }
  }

  const chosen = preview ? tickedRefs(preview, off).length : 0;
  return (
    <Card className="mb-4" role="region" aria-labelledby="gmail-alerts-title">
      <h2 id="gmail-alerts-title" className="font-semibold">
        From your Gmail: LinkedIn job alerts
      </h2>
      <p className="mt-1 text-sm text-muted">
        Skip the copy and paste. Press the button and we read your recent LinkedIn job-alert emails, then show the jobs in them. We look only at mail from LinkedIn&apos;s job-alert
        addresses, from the last two weeks, only when you press it. Nothing is kept from your mailbox except the jobs you tick, and we never change or send anything in Gmail.
      </p>
      {!connected ? (
        <p className="mt-3 text-sm">
          <Link to="/profile/connections" className="link-target text-brand underline">
            Connect your Google account
          </Link>{" "}
          first. You can switch it off again any time.
        </p>
      ) : (
        <div className="mt-3">
          <Button variant="outline" onClick={look} disabled={busy}>
            {busy && !preview ? "Reading your Gmail…" : preview ? "Look again" : "Look for LinkedIn alerts in my Gmail"}
          </Button>
        </div>
      )}
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {preview && (
        <div className="mt-4" aria-live="polite">
          <p className="font-medium">{previewHeadline(preview)}</p>
          {preview.problems.map((p) => (
            <p key={p} className="mt-1 text-sm text-muted">
              {p}
            </p>
          ))}
          {preview.rows.length > 0 && <EmailRowsTable rows={preview.rows} off={off} setOff={setOff} caption="Jobs found in your LinkedIn alert emails" />}
          <div className="mt-3 flex flex-wrap gap-2">
            {preview.rows.length > 0 && (
              <Button onClick={add} disabled={busy || chosen === 0}>
                {busy ? "Adding…" : `Add selected (${chosen})`}
              </Button>
            )}
            <Button variant="ghost" onClick={() => setPreview(null)} disabled={busy}>
              Close
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
}
