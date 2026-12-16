import { useEffect, useRef, useState, type FormEvent } from "react";
import { auth, post, useResource } from "./live";
import { CareOSLogo, CareOSMark } from "./branding";
import "./accessDialog.css";

export type AccessMode = "staff" | "patient";
type DemoLogin = Partial<Record<AccessMode, { username: string; password: string }>>;

function Password({ activate }: { activate: boolean }) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="entry-password">
      <label>
        {activate ? "Choose a new password" : "Password"}
        <input
          name="password"
          type={visible ? "text" : "password"}
          placeholder="Enter password"
          autoComplete={activate ? "new-password" : "current-password"}
          maxLength={1024}
          required
        />
      </label>
      <button
        type="button"
        aria-label={visible ? "Hide password" : "Show password"}
        onClick={() => setVisible(!visible)}
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.7"
          aria-hidden="true"
        >
          <path d="M2 12Q12 -3 22 12Q12 27 2 12Z" />
          <circle cx="12" cy="12" r="3" />
          {visible && <path d="M3 3L21 21" />}
        </svg>
      </button>
    </div>
  );
}

function Username() {
  return (
    <label>
      Username
      <input
        name="username"
        placeholder="Enter username"
        autoComplete="username"
        required
        maxLength={150}
      />
    </label>
  );
}

export function AccessDialog({
  initial,
  invitation = "",
  name,
  close,
  complete,
}: {
  initial: AccessMode;
  invitation?: string;
  name: string;
  close: () => void;
  complete: (admin: boolean) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const patient = initial === "patient";
  const [activate, setActivate] = useState(patient && !!invitation);
  const [saved, setSaved] = useState(false);
  const local = ["localhost", "127.0.0.1"].includes(location.hostname);
  const demo = useResource<DemoLogin>(
    local && !activate && !saved ? (patient ? "auth/demo-otp/?patient=1" : "auth/demo-otp/") : null,
  ).value?.[initial];

  useEffect(() => {
    const node = ref.current!;
    node.showModal();
    node
      .querySelector<HTMLInputElement>(".entry-admin input")
      ?.focus({ preventScroll: true });
    return () => node.close();
  }, [initial]);
  async function submitLogin(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    setBusy(true);
    setError("");
    try {
      if (activate) {
        await post("chart/activate/", { ...fields, code: invitation });
        setSaved(true);
        setActivate(false);
        setBusy(false);
        return;
      }
      await auth("login", { ...fields, workspace: initial });
      complete(!patient);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Please try again.");
      setBusy(false);
    }
  }
  return (
    <dialog
      className="entry"
      ref={ref}
      aria-labelledby="entry-heading"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <div className="entry-top">
        <h1 id="entry-heading">
          <CareOSMark onDark />
          {name}
        </h1>
        <button
          className="entry-close"
          disabled={busy}
          aria-label="Close"
          onClick={close}
        >
          ×
        </button>
      </div>
      <section
        className="entry-admin"
        aria-label={patient ? "Patient login" : "Staff login"}
      >
        <CareOSLogo />
        <h2>
          {activate
            ? "Activate your account"
            : patient
              ? "Patient Login"
              : "Staff Login"}
        </h2>
        <p>
          {saved
            ? "Password saved. Sign in with your User ID."
            : activate
              ? "Enter your hospital User ID and choose a password."
              : patient
                ? "Access your appointments, reports and hospital records."
                : "Open your authorised hospital workspace."}
        </p>
        <form key={String(activate)} onSubmit={submitLogin}>
          <fieldset disabled={busy}>
            {demo && (
              <button className="entry-demo" type="button" onClick={(event) => {
                const fields = event.currentTarget.form?.elements;
                const username = fields?.namedItem("username");
                const password = fields?.namedItem("password");
                if (!(username instanceof HTMLInputElement) || !(password instanceof HTMLInputElement)) return;
                username.value = demo.username;
                password.value = demo.password;
                setError("");
                username.focus();
              }}>
                Autofill demo login
              </button>
            )}
            <Username />
            <Password activate={activate} />
            {error && <p role="alert">{error}</p>}
            <button className="entry-submit" type="submit">
              {busy
                ? "Please wait…"
                : activate
                  ? "Set password"
                  : patient
                    ? "Sign in"
                    : "Log in to CRM"}
            </button>
            <details>
              <summary>
                {patient
                  ? "Need access or forgot your details?"
                  : "Forgot password?"}
              </summary>
              <p>
                {patient
                  ? "Bring identification to reception to recover your User ID or get a one-time password setup link. No new registration is needed."
                  : "Contact your facility administrator for a password reset."}
              </p>
            </details>
          </fieldset>
        </form>
      </section>
    </dialog>
  );
}
