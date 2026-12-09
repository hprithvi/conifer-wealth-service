import { createContext, useContext, type ReactNode } from "react";

import type { CasService } from "./types";

const Ctx = createContext<CasService | null>(null);

export function CasServiceProvider({ service, children }: { service: CasService; children: ReactNode }) {
  return <Ctx.Provider value={service}>{children}</Ctx.Provider>;
}

export function useCasService(): CasService {
  const s = useContext(Ctx);
  if (!s) throw new Error("useCasService must be used inside CasServiceProvider");
  return s;
}

/** Until the backend upload endpoint ships, the real build says so instead of pretending. */
export const unavailableCasService: CasService = {
  async parse() {
    throw new Error("CAS upload is not available yet");
  },
};
