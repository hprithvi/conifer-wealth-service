import { track } from "../analytics";
import { useAuth } from "../auth/AuthProvider";

export function Dashboard() {
  const { user, signOut } = useAuth();
  return (
    <main>
      <header className="row space">
        <p className="hint">Logged in as {user?.email}</p>
        <button className="link" onClick={() => void signOut("user")}>Log out</button>
      </header>
      <section className="card">
        <h1>Your portfolios</h1>
        <p>You haven't added a portfolio yet.</p>
        <div className="row">
          <button disabled title="Coming in the next release">Upload your CAS</button>
          <button className="secondary" disabled title="Coming in the next release">Enter holdings by hand</button>
        </div>
        <p>
          <a href="/sample-report" onClick={() => track("sample_report_viewed")}>See a sample report</a>
        </p>
      </section>
    </main>
  );
}
