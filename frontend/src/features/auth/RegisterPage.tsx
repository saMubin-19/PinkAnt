import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { Button } from "../../components/ui/Button";
import { FeedbackMessage } from "../../components/ui/FeedbackMessage";
import { RouteNotice } from "../../components/ui/RouteNotice";
import { TextField } from "../../components/ui/TextField";
import { ApiError } from "../../lib/api/client";
import { registerCustomer } from "./authApi";

export function RegisterPage() {
  const [complete, setComplete] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setPending(true);
    setError(null);
    try {
      await registerCustomer({
        email: String(form.get("email")),
        password: String(form.get("password")),
        display_name: String(form.get("display_name")),
        phone: String(form.get("phone") || "") || undefined,
      });
      setComplete(true);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Your account could not be created.");
    } finally {
      setPending(false);
    }
  }

  if (complete) {
    return (
      <section className="auth-page content-width">
        <RouteNotice title="Your account is ready" action={<Link className="button-primary" to="/login">Continue to sign in</Link>}>
          <p>Sign in with the email and password you just registered.</p>
        </RouteNotice>
      </section>
    );
  }

  return (
    <section className="auth-page content-width">
      <div className="auth-page__intro">
        <p className="eyebrow">Your PinkAnt account</p>
        <h1 className="page-heading">Make room for a good find.</h1>
        <p className="body-copy">Create an account to keep your orders and marketplace conversations together.</p>
      </div>
      <form className="auth-form" onSubmit={submit}>
        <h2>Create account</h2>
        <TextField id="register-name" label="Name" name="display_name" autoComplete="name" minLength={1} maxLength={120} required />
        <TextField id="register-email" label="Email address" name="email" autoComplete="email" type="email" minLength={5} maxLength={320} required />
        <TextField id="register-phone" label="Phone" optional name="phone" autoComplete="tel" maxLength={32} />
        <TextField id="register-password" label="Password" name="password" autoComplete="new-password" type="password" minLength={12} maxLength={256} required />
        {error && <FeedbackMessage tone="error">{error}</FeedbackMessage>}
        <Button className="auth-form__submit" type="submit" disabled={pending}>{pending ? "Creating account…" : "Create account"}</Button>
        <p className="auth-form__switch">Already registered? <Link to="/login">Sign in</Link></p>
      </form>
    </section>
  );
}
