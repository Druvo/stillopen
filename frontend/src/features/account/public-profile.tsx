"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Badge, Button, Card, ErrorBox, Loading, Notice, PageHeader } from "@/components/ui";
import { CheckField, FormError, SelectField, TextAreaField, TextField, useSubmit } from "@/components/form";
import { errorText } from "@/lib/api";
import { notify } from "@/lib/toast";
import { accountApi, type PublicProfile } from "./api";

const KEY = ["account", "public-profile"] as const;
type Draft = Omit<PublicProfile, "site_enabled" | "blocked" | "live" | "path" | "directory_path" | "modes">;

const FIELDS = ["slug", "published", "indexable", "display_name", "headline", "summary", "location", "skills", "years_experience", "open_to_work", "open_to_roles", "work_mode", "availability", "contact_email", "website_url", "linkedin_url", "github_url", "facebook_url", "instagram_url"] as const;

function toDraft(p: PublicProfile): Draft {
  return Object.fromEntries(FIELDS.map((k) => [k, p[k]])) as Draft;
}

export function PublicProfilePage() {
  const client = useQueryClient();
  const query = useQuery({ queryKey: KEY, queryFn: accountApi.publicProfile });
  const [draft, setDraft] = useState<Draft | null>(null);
  const form = useSubmit();
  useEffect(() => {
    if (query.data && !draft) setDraft(toDraft(query.data));
  }, [query.data, draft]);

  const info = query.data;
  if (!info || !draft) return query.isError ? <ErrorBox message={errorText(query.error, "We could not load your public profile.")} onRetry={() => query.refetch()} /> : <Loading what="your public profile" />;
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft({ ...draft, [key]: value });
  const text = (key: keyof Draft) => ({ value: (draft[key] as string) ?? "", onChange: (e: { target: { value: string } }) => set(key, e.target.value as never), errors: form.fields[key] });

  const save = form.handle(async () => {
    const saved = await accountApi.savePublicProfile(draft);
    client.setQueryData(KEY, saved);
    setDraft(toDraft(saved));
    notify(saved.published ? "Your public profile is saved." : "Saved. Your page is still private.");
  });
  const takeDown = async () => {
    if (!window.confirm("Delete your public profile and everything typed into it? Your page will stop working straight away.")) return;
    await accountApi.deletePublicProfile();
    setDraft(null);
    await client.invalidateQueries({ queryKey: KEY });
    notify("Your public profile was deleted.");
  };

  return (
    <>
      <PageHeader title="Public profile" />
      <p className="mb-4 text-sm text-muted">
        A page anyone can read, with no sign-in, that shows up as a card in the candidate directory. It is <strong>off until you publish it</strong>, it shows only what you type here, and it never uses your account email, CV, notes or jobs. You can take it down at any time.
      </p>
      {!info.site_enabled && <div className="mb-4"><Notice tone="info">The site owner has switched public profiles off, so no page is shown right now.</Notice></div>}
      {info.blocked && <div className="mb-4"><Notice tone="error">The site owner has hidden your page. Contact them if you think this is a mistake.</Notice></div>}
      {info.live && (
        <div className="mb-4">
          <Notice tone="success">
            Your page is live: <a className="underline" href={info.path} target="_blank" rel="noopener noreferrer">{window.location.origin + info.path}</a> <Badge tone="good">public</Badge>
          </Notice>
        </div>
      )}
      <form onSubmit={save} className="space-y-4">
        <Card>
          <h2 className="mb-3 font-semibold">Show my page</h2>
          <CheckField label="Publish my public profile" hint="Needs a name and a headline. Off keeps everything private." checked={draft.published} onChange={(e) => set("published", e.target.checked)} errors={form.fields.published} />
          <CheckField label="Let search engines such as Google list my page" hint="Off by default: only people with your link or in the directory find you." checked={draft.indexable} onChange={(e) => set("indexable", e.target.checked)} errors={form.fields.indexable} />
          <TextField label="Page address" hint={`/people/${draft.slug || "your-name-1a2b"}/ (leave blank to get one made from your name)`} maxLength={40} {...text("slug")} />
        </Card>

        <Card>
          <h2 className="mb-3 font-semibold">About you</h2>
          <TextField label="Name to show" maxLength={80} {...text("display_name")} />
          <TextField label="Headline" hint="One line, for example: Senior .NET engineer." maxLength={120} {...text("headline")} />
          <TextAreaField label="About" rows={5} maxLength={1500} hint="A few sentences. Everyone can read this." {...text("summary")} />
          <TextField label="Where you are" hint="A city or a country: as general as you like." maxLength={80} {...text("location")} />
          <TextField label="Years of experience" type="number" min={0} max={60} value={draft.years_experience ?? ""} onChange={(e) => set("years_experience", e.target.value === "" ? null : Number(e.target.value))} errors={form.fields.years_experience} />
          <TextAreaField label="Skills (one per line, up to 20)" rows={5} {...text("skills")} />
        </Card>

        <Card>
          <h2 className="mb-3 font-semibold">Open to work</h2>
          <CheckField label="Show an “Open to work” badge" checked={draft.open_to_work} onChange={(e) => set("open_to_work", e.target.checked)} errors={form.fields.open_to_work} />
          <TextAreaField label="Roles you are open to (one per line, up to 8)" rows={3} {...text("open_to_roles")} />
          <SelectField label="How you want to work" value={draft.work_mode} onChange={(e) => set("work_mode", e.target.value)} errors={form.fields.work_mode}>
            {info.modes.map((m) => (
              <option key={m.value} value={m.value}>{m.label}</option>
            ))}
          </SelectField>
          <TextField label="When you can start" hint="For example: Available in 30 days." maxLength={60} {...text("availability")} />
        </Card>

        <Card>
          <h2 className="mb-1 font-semibold">How to reach you</h2>
          <p className="mb-3 text-sm text-muted">Only what you fill in is shown, to anyone who opens your page. Leave a box empty to show nothing. Use a full https:// address for links.</p>
          <TextField label="Contact email" type="email" hint="Public: anyone can read it. Use an address you are happy to share." maxLength={120} {...text("contact_email")} />
          <TextField label="Website" placeholder="https://" {...text("website_url")} />
          <TextField label="LinkedIn" placeholder="https://www.linkedin.com/in/…" {...text("linkedin_url")} />
          <TextField label="GitHub" placeholder="https://github.com/…" {...text("github_url")} />
          <TextField label="Facebook" placeholder="https://www.facebook.com/…" {...text("facebook_url")} />
          <TextField label="Instagram" placeholder="https://www.instagram.com/…" {...text("instagram_url")} />
        </Card>

        <FormError message={form.error} />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={form.busy}>{form.busy ? "Saving…" : "Save"}</Button>
          <a className="text-sm underline" href={info.directory_path} target="_blank" rel="noopener noreferrer">See the directory</a>
          {info.slug && <button type="button" className="text-sm text-bad underline" onClick={takeDown}>Delete my public profile</button>}
        </div>
      </form>
    </>
  );
}
