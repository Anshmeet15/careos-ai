import { useEffect, useRef, useState, type FormEvent } from "react";
import { post } from "./live";

export function ContactDialog({ close }: { close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [key] = useState(() => Array.from(crypto.getRandomValues(new Uint8Array(16)),
    byte => byte.toString(16).padStart(2, "0")).join(""));
  const [reference, setReference] = useState<number>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError("");
    try {
      const result = await post<{ id: number }>("hospital/contact/", { ...fields, request_key: key });
      setReference(result.id);
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <dialog ref={dialog} className="contact-popup" aria-labelledby="contact-popup-title"
    onCancel={event => { event.preventDefault(); if (!busy) close(); }}>
    <div className="contact-popup-heading">
      <h2 id="contact-popup-title">Contact Us</h2>
      <button type="button" className="hs-btn hs-outline" aria-label="Close contact form" disabled={busy} onClick={close}>×</button>
    </div>
    {reference ? <>
      <p role="status">Message #{reference} received by reception.</p>
      <button type="button" className="hs-btn" onClick={close}>Done</button>
    </> : <form onSubmit={send}>
      <p>Send a message to hospital reception.</p>
      <label>Name<input name="name" autoComplete="name" maxLength={150} required autoFocus /></label>
      <label>Email<input name="email" type="email" autoComplete="email" maxLength={254} required /></label>
      <label>Message<textarea name="message" rows={4} maxLength={2000} required /></label>
      <button className="hs-btn" type="submit" disabled={busy}>{busy ? "Sending…" : "Send message"}</button>
      {error && <p role="alert">{error}</p>}
    </form>}
  </dialog>;
}
