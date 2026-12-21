import { useEffect, useState } from "react";
import { ArrowLeft, Mail, Phone, Shield, Smartphone, User } from "lucide-react";
import {
  fetchAuthProviders,
  loginAccount,
  registerAccount,
  sendOtp,
  startOAuth,
  verifyOtp,
  type AuthProvidersStatus,
  type AuthSessionResponse,
} from "../api/client";

type LoginTab = "password" | "email_otp" | "phone_otp";

interface LoginPageProps {
  onAuthenticated: (session: AuthSessionResponse) => void;
  onBackToShowcase: () => void;
  onSkipToApp: () => void;
}

export function LoginPage({
  onAuthenticated,
  onBackToShowcase,
  onSkipToApp,
}: LoginPageProps) {
  const [tab, setTab] = useState<LoginTab>("password");
  const [pwMode, setPwMode] = useState<"login" | "register">("login");
  const [providers, setProviders] = useState<AuthProvidersStatus | null>(null);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const [otpTarget, setOtpTarget] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [devCodeHint, setDevCodeHint] = useState("");

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    void fetchAuthProviders()
      .then(setProviders)
      .catch(() => setProviders(null));
  }, []);

  const resetFeedback = () => {
    setError("");
    setNotice("");
    setDevCodeHint("");
  };

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    resetFeedback();
    setBusy(true);
    try {
      const session =
        pwMode === "login"
          ? await loginAccount(email, password)
          : await registerAccount(email, name, password);
      onAuthenticated(session);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSendOtp = async () => {
    resetFeedback();
    setBusy(true);
    try {
      const channel = tab === "phone_otp" ? "phone" : "email";
      const res = await sendOtp(channel, otpTarget);
      setOtpSent(true);
      if (res.provider_delivered) {
        setNotice(`Verification code sent to ${res.target}. Expires in 5 minutes.`);
      } else {
        setNotice(`Demo mode (no SMTP/SMS provider configured). Use the code below to verify.`);
        if (res.dev_code) {
          setDevCodeHint(res.dev_code);
          setOtpCode(res.dev_code);
        }
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to send verification code");
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    resetFeedback();
    setBusy(true);
    try {
      const channel = tab === "phone_otp" ? "phone" : "email";
      const session = await verifyOtp(channel, otpTarget, otpCode, name || undefined);
      onAuthenticated(session);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Invalid verification code");
    } finally {
      setBusy(false);
    }
  };

  const handleOAuth = async (provider: "google" | "github") => {
    resetFeedback();
    setBusy(true);
    try {
      const res = await startOAuth(provider);
      window.location.href = res.url;
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `Could not start ${provider} sign-in`);
      setBusy(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-topbar">
        <button type="button" className="btn btn-rail" onClick={onBackToShowcase}>
          <ArrowLeft size={14} /> Showcase
        </button>
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <Shield size={16} strokeWidth={2.2} />
          </div>
          <strong>AgentGate Studio</strong>
        </div>
        <button type="button" className="btn btn-rail" onClick={onSkipToApp}>
          Open App →
        </button>
      </div>

      <main className="login-center">
        <section className="login-card" aria-label="Sign in to AgentGate Studio">
          <div>
            <h1 style={{ margin: 0, fontSize: 22 }}>Welcome to AgentGate Studio</h1>
            <p className="panel-desc" style={{ margin: "6px 0 0" }}>
              Sign in with Google, GitHub, email, or phone OTP to access your workspaces.
            </p>
          </div>

          {providers && (providers.google || providers.github) ? (
            <>
              <div className="login-oauth-grid">
                {providers.google ? (
                  <button
                    type="button"
                    className="btn login-oauth-btn"
                    disabled={busy}
                    onClick={() => void handleOAuth("google")}
                  >
                    <span>Continue with Google</span>
                  </button>
                ) : null}
                {providers.github ? (
                  <button
                    type="button"
                    className="btn login-oauth-btn"
                    disabled={busy}
                    onClick={() => void handleOAuth("github")}
                  >
                    <span>Continue with GitHub</span>
                  </button>
                ) : null}
              </div>
              <div className="login-divider mono">OR</div>
            </>
          ) : null}

          <div className="wb-subtabs" role="tablist" aria-label="Sign-in method">
            {(
              [
                ["password", "Email & Password", User],
                ["email_otp", "Email OTP", Mail],
                ["phone_otp", "Phone OTP", Phone],
              ] as const
            ).map(([id, label, Icon]) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={tab === id}
                className={`wb-subtab-btn ${tab === id ? "is-active" : ""}`}
                onClick={() => {
                  setTab(id);
                  setOtpSent(false);
                  resetFeedback();
                }}
              >
                <Icon size={13} aria-hidden="true" />
                {label}
              </button>
            ))}
          </div>

          {error && <div className="error-banner">{error}</div>}
          {notice && (
            <div className="wb-import-preview" style={{ display: "grid", gap: 4 }}>
              <span>{notice}</span>
              {devCodeHint && (
                <strong className="mono" style={{ fontSize: 16, letterSpacing: "0.2em" }}>
                  CODE: {devCodeHint}
                </strong>
              )}
            </div>
          )}

          {tab === "password" ? (
            <form onSubmit={handlePasswordSubmit} style={{ display: "grid", gap: 12 }}>
              <div style={{ display: "flex", gap: 6 }}>
                <button
                  type="button"
                  className={pwMode === "login" ? "btn btn-primary" : "btn"}
                  onClick={() => setPwMode("login")}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  className={pwMode === "register" ? "btn btn-primary" : "btn"}
                  onClick={() => setPwMode("register")}
                >
                  Create Account
                </button>
              </div>
              {pwMode === "register" && (
                <label className="field-label">
                  FULL NAME
                  <input
                    className="tester-input"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Sathya Reddy"
                    required
                  />
                </label>
              )}
              <label className="field-label">
                EMAIL
                <input
                  className="tester-input"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  required
                />
              </label>
              <label className="field-label">
                PASSWORD
                <input
                  className="tester-input"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Minimum 6 characters"
                  minLength={6}
                  required
                />
              </label>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? "Please wait..." : pwMode === "login" ? "Sign In" : "Create Account"}
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifyOtp} style={{ display: "grid", gap: 12 }}>
              <label className="field-label">
                {tab === "phone_otp" ? "PHONE NUMBER" : "EMAIL ADDRESS"}
                <input
                  className="tester-input"
                  type={tab === "phone_otp" ? "tel" : "email"}
                  value={otpTarget}
                  onChange={(e) => setOtpTarget(e.target.value)}
                  placeholder={tab === "phone_otp" ? "+91 9876543210" : "you@example.com"}
                  required
                />
              </label>

              {!otpSent ? (
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={busy || !otpTarget.trim()}
                  onClick={() => void handleSendOtp()}
                >
                  <Smartphone size={14} /> {busy ? "Sending..." : "Send 6-Digit OTP"}
                </button>
              ) : (
                <>
                  <label className="field-label">
                    NAME (optional for new accounts)
                    <input
                      className="tester-input"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="Your name"
                    />
                  </label>
                  <label className="field-label">
                    6-DIGIT VERIFICATION CODE
                    <input
                      className="tester-input mono"
                      value={otpCode}
                      onChange={(e) => setOtpCode(e.target.value)}
                      placeholder="123456"
                      maxLength={6}
                      required
                    />
                  </label>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button type="submit" className="btn btn-primary" disabled={busy} style={{ flex: 1 }}>
                      {busy ? "Verifying..." : "Verify & Sign In"}
                    </button>
                    <button type="button" className="btn" disabled={busy} onClick={() => void handleSendOtp()}>
                      Resend
                    </button>
                  </div>
                </>
              )}
            </form>
          )}

          <div style={{ textAlign: "center", paddingTop: 4 }}>
            <button type="button" className="btn-ghost btn-sm" onClick={onBackToShowcase}>
              Try the Live Prompt-Injection Demo without signing in →
            </button>
          </div>
        </section>
      </main>
    </div>
  );
}
