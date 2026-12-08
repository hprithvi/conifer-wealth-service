import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import { App } from "../App";
import type { AuthClient } from "../auth/authClient";
import { AuthProvider } from "../auth/AuthProvider";

export function renderApp(client: AuthClient, path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider client={client}>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}
