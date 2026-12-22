import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { Button } from "../../components/ui/Button";
import { FeedbackMessage } from "../../components/ui/FeedbackMessage";
import { RouteNotice } from "../../components/ui/RouteNotice";
import { TextField } from "../../components/ui/TextField";
import { ApiError } from "../../lib/api/client";
import { useAuth } from "./AuthContext";

function safeDestination(value: unknown): string {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//")) return "/profile";
  return value;
}

export function LoginPage() {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await login({ email, password });
      const state = location.state as { from?: unknown } | null;
      navigate(safeDestination(state?.from), { replace: true });
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Sign-in could not be completed.");
    } finally {
      setPending(false);
    }
  }

  if (user) return <RouteNotice title="You are already signed in" action={<Link className="button-primary" to="/profile">Go to your account</Link>} />;

  return (
    <section className="auth-page content-width">
      <div className="auth-page__intro">
        <p className="eyebrow">Welcome back</p>
        <h1 className="page-heading">Good to see you.</h1>
        <p className="body-copy">Sign in to continue to your orders, conversations and saved marketplace details.</p>
      </div>
      <form className="auth-form" onSubmit={submit}>
        <h2>Sign in</h2>
        <TextField id="login-email" label="Email address" autoComplete="email" type="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
        <TextField id="login-password" label="Password" autoComplete="current-password" type="password" required value={password} onChange={(event) => setPassword(event.target.value)} />
        {error && <FeedbackMessage tone="error">{error}</FeedbackMessage>}
        <Button className="auth-form__submit" type="submit" disabled={pending}>{pending ? "Signing in…" : "Sign in"}</Button>
        <p className="auth-form__switch">New to PinkAnt? <Link to="/register">Create an account</Link></p>
      </form>
    </section>
  );
}
