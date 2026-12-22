import { Link, Navigate, Outlet, useLocation } from "react-router";
import { useAuth } from "../features/auth/AuthContext";
import { RouteNotice } from "../components/ui/RouteNotice";

type RequireAuthProps = { roles?: string[] };

export function RequireAuth({ roles }: RequireAuthProps) {
  const { user, status, error, retrySession } = useAuth();
  const location = useLocation();

  if (status === "loading") {
    return <RouteNotice title="Checking your session" />;
  }
  if (status === "error") {
    return (
      <RouteNotice title="We could not verify your session">
        <p>{error ?? "Please try again."}</p>
        <button className="button-secondary" type="button" onClick={retrySession}>Try again</button>
      </RouteNotice>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}` }} />;
  }
  if (roles && !roles.some((role) => user.roles.includes(role))) {
    return (
      <RouteNotice title="This workspace is not available to this account">
        <p>Access follows the roles assigned by PinkAnt. A seller workspace is available after seller approval.</p>
        <Link className="button-secondary" to="/">Return to the marketplace</Link>
      </RouteNotice>
    );
  }
  return <Outlet />;
}
