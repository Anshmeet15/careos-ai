import { useEffect, useRef, useState, type FormEvent } from "react";
import { auth, post, useResource } from "./live";
import { Icon } from "./icons";
import "./accessDialog.css";

export type AccessMode = "patient" | "staff" | "signup";
type Demo = { enabled: boolean; sample?: string; email?: string };
type Method = "otp" | "password" | "name" | "register";
const endpoint = "auth/demo-otp/";

function Password({ create = false }: { create?: boolean }) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="entry-password">
      <label>
        {create ? "Create password (8+ characters)" : "Password"}
        <input
          name="password"
          type={visible ? "text" : "password"}
          placeholder={create ? "Create a password" : "Enter password"}
          autoComplete={create ? "new-password" : "current-password"}
          minLength={create ? 8 : undefined}
          maxLength={1024}
          required
        />
      </label>
      <button
        type="button"
        aria-label={visible ? "Hide password" : "Show password"}
        onClick={() => setVisible(!visible)}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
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
      <input name="username" placeholder="Enter username" autoComplete="username" required maxLength={150} />
    </label>
  );
}

function Identity({ register, demo }: { register: boolean; demo: boolean }) {
  const [custom, setCustom] = useState<string>();
  const [name, setName] = useState("");
  const [suffix] = useState(() => Math.floor(1000 + Math.random() * 9000));
  const first = name
    .trim()
    .split(/\s+/)[0]
    .normalize("NFKD")
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "")
    .slice(0, 24);
  return (
    <>
      <label>
        Full name
        <input
          name="name"
          placeholder="Your full name"
          autoComplete="name"
          maxLength={150}
          required
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      <label>
        Date of birth
        <input type="date" name="birth_date" autoComplete="bday" required />
      </label>
      {register && (
        <>
          <label>
            Mobile number
            <input
              type="tel"
              name="phone"
              autoComplete="tel"
              placeholder="10-digit mobile number"
              maxLength={30}
              required
            />
          </label>
          <label>
            Email (optional)
            <input name="email" type="email" autoComplete="email" placeholder="you@example.com" maxLength={254} />
          </label>
          {!demo && (
            <label>
              Username (editable)
              <input
                name="username"
                autoComplete="username"
                required
                maxLength={150}
                value={custom ?? (name.trim() ? (first || "patient") + suffix : "")}
                onChange={(e) => setCustom(e.target.value)}
              />
            </label>
          )}
        </>
      )}
    </>
  );
}

function UserForm({
  demo,
  initial,
  done,
  busy,
  setBusy,
}: {
  demo: Demo;
  initial: AccessMode;
  done: () => void;
  busy: boolean;
  setBusy: (state: boolean) => void;
}) {
  const [method, setMethod] = useState<Method>(
    initial === "signup"
      ? "register"
      : location.hash === "#patient-login"
        ? "name"
        : demo.enabled
          ? "otp"
          : "password",
  );
  const [identifier, setIdentifier] = useState("");
  const [challenge, setChallenge] = useState<{ demo_code: string; expires_in: number }>();
  const [error, setError] = useState("");
  const register = method === "register";
  const otp = method === "otp" || (register && demo.enabled);
  const [details, setDetails] = useState<Record<string, FormDataEntryValue>>({});
  const mode = register ? "register" : "login";

  function change(next: Method) {
    setMethod(next);
    setChallenge(undefined);
    setError("");
    setDetails({});
  }
  async function submit(event: FormEvent<HTMLFormElement>, resend = false) {
    event.preventDefault();
    if (busy) return;
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError("");
    try {
      if (otp) {
        if (!challenge || resend) {
          const input = resend ? details : fields;
          const result = await post<{ demo_code: string; expires_in: number }>(endpoint, { ...input, mode });
          setDetails(input);
          setChallenge(result);
          setBusy(false);
          return;
        }
        await post(endpoint, { ...details, mode, code: fields.code });
      } else if (register) await post("patient-portal/registration/", fields);
      else if (method === "name") await post("patient-portal/name-login/", fields);
      else await auth("login", { ...fields, workspace: "patient" });
      done();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Please try again.");
      setBusy(false);
    }
  }
  return (
    <form
      onSubmit={(e) => submit(e, (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "resend")}
    >
      <fieldset disabled={busy}>
        {!register && !challenge && demo.enabled && (
          <div className="entry-method">
            <button type="button" aria-pressed={otp} onClick={() => change("otp")}>
              OTP
            </button>
            <button type="button" aria-pressed={!otp} onClick={() => change("password")}>
              Password
            </button>
          </div>
        )}
        {challenge ? (
          <>
            <div className="entry-demo" role="status">
              Demo OTP <strong>{challenge.demo_code}</strong>
              <small>Valid for {challenge.expires_in / 60} minutes. No SMS or email was sent.</small>
            </div>
            <label>
              Enter OTP
              <input
                key={challenge.demo_code}
                name="code"
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength={6}
                autoComplete="one-time-code"
                placeholder="6-digit code"
                required
                autoFocus
              />
            </label>
          </>
        ) : (
          <div className="entry-fields" key={method}>
            {method === "otp" ? (
              <>
                <label>
                  Mobile number or email
                  <input
                    name="identifier"
                    type="text"
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    placeholder="Enter mobile number or email"
                    autoComplete="username"
                    maxLength={254}
                    required
                  />
                </label>
                {demo.sample && (
                  <div className="entry-demo">
                    Try a demo account
                    <div className="entry-pair">
                      {[demo.sample, demo.email].map(
                        (value) =>
                          value && (
                            <button key={value} type="button" onClick={() => setIdentifier(value)}>
                              {value}
                            </button>
                          ),
                      )}
                    </div>
                  </div>
                )}
              </>
            ) : method === "password" ? (
              <Username />
            ) : (
              <Identity register={register} demo={demo.enabled} />
            )}
            {!otp && <Password create={register} />}
            {!register && !otp && (
              <button type="button" onClick={() => change(method === "name" ? "password" : "name")}>
                {method === "name" ? "Use username" : "Use name and date of birth"}
              </button>
            )}
            {otp && <small>Local demo only. Use synthetic details. The OTP appears here.</small>}
          </div>
        )}
        {error && <p role="alert">{error}</p>}
        <button type="submit" className="entry-submit">
          {busy
            ? "Please wait…"
            : challenge
              ? register
                ? "Verify & register"
                : "Verify & log in"
              : otp
                ? "Get OTP"
                : register
                  ? "Register"
                  : "Log in"}
        </button>
        {challenge && (
          <div className="entry-pair">
            <button type="button" onClick={() => change(method)}>
              Start over
            </button>
            <button type="submit" value="resend" formNoValidate>
              Get new OTP
            </button>
          </div>
        )}
        {!challenge && (
          <div className="entry-link">
            {register ? "Already registered?" : "New here?"}{" "}
            <button
              type="button"
              onClick={() => change(register ? (demo.enabled ? "otp" : "password") : "register")}
            >
              {register ? "Log in" : "Register"}
            </button>
          </div>
        )}
      </fieldset>
    </form>
  );
}

export function AccessDialog({
  initial,
  name,
  close,
  complete,
}: {
  initial: AccessMode;
  name: string;
  close: () => void;
  complete: (admin: boolean) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const admin = initial === "staff";
  const [busy, setBusy] = useState<"admin" | "user">();
  const [error, setError] = useState("");
  const demo = useResource<Demo>(admin ? null : endpoint);
  useEffect(() => {
    const node = ref.current!;
    node.showModal();
    if (initial === "staff")
      node.querySelector<HTMLInputElement>(".entry-admin input")?.focus({ preventScroll: true });
    return () => node.close();
  }, [initial]);
  async function submitAdmin(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    setBusy("admin");
    setError("");
    try {
      await auth("login", { ...fields, workspace: "staff" });
      complete(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Please try again.");
      setBusy(undefined);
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
          <Icon name="doctor" />
          {name}
        </h1>
        <button className="entry-close" disabled={!!busy} aria-label="Close" onClick={close}>
          ×
        </button>
      </div>
      {!admin ? (
        <section className="entry-user" aria-label="User login">
          <i>
            <Icon name="person" />
          </i>
          <h2>User Login</h2>
          <p>Book appointments and view your records.</p>
          {demo.value || demo.error ? (
            <UserForm
              initial={initial}
              demo={demo.value || { enabled: false }}
              busy={!!busy}
              setBusy={(state) => setBusy(state ? "user" : undefined)}
              done={() => complete(false)}
            />
          ) : (
            <p role="status">Checking login options…</p>
          )}
        </section>
      ) : (
        <section className="entry-admin" aria-label="Admin login">
          <i>
            <Icon name="doctor" />
          </i>
          <h2>Admin Portal</h2>
          <p>Open your authorised hospital workspace.</p>
          <form onSubmit={submitAdmin}>
            <fieldset disabled={!!busy}>
              <Username />
              <Password />
              {error && <p role="alert">{error}</p>}
              <button className="entry-submit" type="submit">
                {busy === "admin" ? "Please wait…" : "Log in to CRM"}
              </button>
              <details>
                <summary>Forgot password?</summary>
                <p>Contact your facility administrator for a password reset.</p>
              </details>
            </fieldset>
          </form>
        </section>
      )}
    </dialog>
  );
}
