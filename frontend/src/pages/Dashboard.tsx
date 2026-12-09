import { Link } from "react-router-dom";

import { track } from "../analytics";
import { useAuth } from "../auth/AuthProvider";
import { inr, usePortfolios } from "../portfolio/PortfolioStore";

export function Dashboard() {
  const { user, signOut } = useAuth();
  const { portfolios } = usePortfolios();
  return (
    <main>
      <header className="row space">
        <p className="hint">Logged in as {user?.email}</p>
        <button className="link" onClick={() => void signOut("user")}>Log out</button>
      </header>
      <section className="card">
        <h1>Your portfolios</h1>
        {portfolios.length === 0 ? (
          <p>You haven't added a portfolio yet. Start with your CAS: it takes about two minutes.</p>
        ) : (
          <ul className="pf-list">
            {portfolios.map((p) => (
              <li key={p.id}>
                <div>
                  <strong>{p.name}</strong> <span className="tag">{p.label}</span>
                  <span className="hint block">{p.holdings.length} holdings · {inr(p.holdings.reduce((s, h) => s + h.value, 0))}</span>
                </div>
                <span className="hint">Report coming in the next build</span>
              </li>
            ))}
          </ul>
        )}
        <div className="row">
          <Link className="button" to="/app/upload">Upload your CAS</Link>
          <button className="secondary" disabled title="Coming in the next release">Enter holdings by hand</button>
        </div>
        <p><Link to="/#expect" onClick={() => track("sample_report_viewed")}>See what a report looks like</Link></p>
      </section>
    </main>
  );
}
