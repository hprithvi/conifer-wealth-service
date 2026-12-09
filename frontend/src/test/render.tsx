import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import { App } from "../App";
import type { AuthClient } from "../auth/authClient";
import { AuthProvider } from "../auth/AuthProvider";
import type { CasService } from "../cas/types";

export function renderApp(client: AuthClient, path = "/", cas?: CasService) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider client={client}>
        <App cas={cas} />
      </AuthProvider>
    </MemoryRouter>,
  );
}
