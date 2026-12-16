import { useRef, useState, type FormEvent } from "react";
import { post } from "./live";

type Phones = { emergency_phone?: string; reception_phone?: string };

function phoneLink(number?: string) {
  const dial = number?.replace(/[ ().-]/g, "") || "";
  return /^\+?[0-9]{3,15}$/.test(dial) ? `tel:${dial}` : undefined;
}

export function EmergencyHelp({ emergency_phone, reception_phone }: Phones) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState<number>();
  const [error, setError] = useState("");
  const emergencyLink = phoneLink(emergency_phone);
  const receptionLink = phoneLink(reception_phone);

  async function requestCallback(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError("");
    try {
      const result = await post<{ id: number }>("hospital/reception-callback/", fields);
      setReceipt(result.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to send the request. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        className="emergency-help-button"
        type="button"
        aria-haspopup="dialog"
        onClick={() => dialog.current?.showModal()}
      >
        Emergency Help
      </button>
      <dialog className="emergency-help" ref={dialog} aria-labelledby="emergency-help-title">
        <div className="emergency-help-heading">
          <h2 id="emergency-help-title">Emergency Help</h2>
          <button type="button" aria-label="Close emergency help" onClick={() => dialog.current?.close()}>
            ×
          </button>
        </div>
        <p>For urgent help in India, call 112 now.</p>
        <a className="emergency-call" href="tel:112">Call an ambulance · 112</a>
        {emergencyLink && <a href={emergencyLink}>Call the hospital emergency desk · {emergency_phone}</a>}
        {receptionLink && <a href={receptionLink}>Call reception · {reception_phone}</a>}
        <details>
          <summary>Request a callback</summary>
          <p>For non-urgent questions, leave your contact details for reception.</p>
          {receipt ? (
            <p role="status">Callback request #{receipt} sent to reception.</p>
          ) : (
            <form onSubmit={requestCallback}>
              <label>
                Your name
                <input name="name" autoComplete="name" maxLength={150} required />
              </label>
              <label>
                Mobile number
                <input name="phone" type="tel" inputMode="numeric" autoComplete="tel-national"
                  pattern="[0-9]{10}" title="Enter a 10-digit mobile number" maxLength={10} required />
              </label>
              {error && <p role="alert">{error}</p>}
              <button type="submit" className="hs-btn" disabled={busy}>
                {busy ? "Sending…" : "Send callback request"}
              </button>
            </form>
          )}
        </details>
      </dialog>
    </>
  );
}
