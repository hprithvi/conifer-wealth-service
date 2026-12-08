import { useAuth } from "../auth/AuthProvider";

export function IdleWarning() {
  const { idleWarning, stayActive, signOut } = useAuth();
  if (!idleWarning) return null;
  return (
    <div role="alertdialog" aria-modal="true" aria-labelledby="idle-title" className="dialog">
      <h2 id="idle-title">Still there?</h2>
      <p>You'll be logged out in 5 minutes because you've been inactive.</p>
      <div className="row">
        <button onClick={stayActive}>Stay logged in</button>
        <button className="link" onClick={() => void signOut("user")}>Log out now</button>
      </div>
    </div>
  );
}
