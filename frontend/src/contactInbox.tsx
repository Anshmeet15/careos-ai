import { useState } from "react";
import { useResource } from "./live";
import { Data } from "./workflow";

type Message = { id: number; name: string; email: string; message: string; created_at: string };
type Inbox = { messages: Message[]; next_before: number | null };
const timestamp = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" });

export function ContactInbox({ scope }: { scope: string }) {
  const [revision, refresh] = useState(0);
  const [before, setBefore] = useState<number>();
  const inbox = useResource<Inbox>(scope + "contact-messages/" + (before ? `?before=${before}` : ""), revision);
  return <section className="panel" aria-label="Contact inbox">
    <div className="row-actions">
      <button type="button" className="action" onClick={() => { setBefore(undefined); refresh(value => value + 1); }}>Refresh messages</button>
      <a className="action" href="/#portal-contact-form" target="_blank" rel="noopener">Open website contact form</a>
    </div>
    <Data state={inbox}>{({ messages, next_before }) => <>
      {!messages.length && <p role="status">No contact messages on this page.</p>}
      {messages.map(row => <article key={row.id} className="panel">
        <h2>Message #{row.id} · {row.name}</h2>
        <p>{row.email} · {timestamp.format(new Date(row.created_at))} IST</p>
        <p style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{row.message}</p>
      </article>)}
      {next_before && <button type="button" className="action" onClick={() => setBefore(next_before)}>Older messages</button>}
    </>}</Data>
  </section>;
}
