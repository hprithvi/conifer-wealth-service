/**
 * Portfolios for this browser session. In-memory until the backend's /v1/portfolios exists;
 * nothing here is written to browser storage, so a refresh clears it.
 */
import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import type { Holding, ParsedCas } from "../cas/types";

export interface Portfolio {
  id: string;
  name: string;
  label: string;
  source: "cas" | "manual" | "model";
  holdings: Holding[];
  createdAt: string;
}

interface Store {
  draft: ParsedCas | null;
  setDraft: (d: ParsedCas | null) => void;
  portfolios: Portfolio[];
  save: (p: Omit<Portfolio, "id" | "createdAt">) => Portfolio;
}

const Ctx = createContext<Store | null>(null);

export function PortfolioProvider({ children }: { children: ReactNode }) {
  const [draft, setDraft] = useState<ParsedCas | null>(null);
  const [portfolios, setPortfolios] = useState<Portfolio[]>([]);
  const value = useMemo<Store>(
    () => ({
      draft,
      setDraft,
      portfolios,
      save(p) {
        const saved = { ...p, id: crypto.randomUUID(), createdAt: new Date().toISOString() };
        setPortfolios((list) => [saved, ...list]);
        return saved;
      },
    }),
    [draft, portfolios],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function usePortfolios(): Store {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("usePortfolios must be used inside PortfolioProvider");
  return ctx;
}

export const inr = (n: number) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(n);

export const pct = (n: number) => `${(n * 100).toFixed(1)}%`;
