/**
 * Demo CAS parser: returns sample holdings for any PDF, so the confirm step can be tried
 * without a backend. Password "wrong" shows the wrong-password state; "empty" the no-holdings
 * state. Sample data only: fund and company names are real, values are invented.
 */
import { CasError, type CasService, type ParsedCas } from "../cas/types";

export const SAMPLE_CAS: ParsedCas = {
  statementDate: "30-Nov-2026",
  source: "CDSL",
  skipped: [{ kind: "bond", count: 1, value: 200000 }],
  warnings: [],
  holdings: [
    { id: "h1", name: "Parag Parikh Flexi Cap Fund", kind: "mutual_fund", variant: "Direct · Growth", group: "Flexi cap", value: 412000, included: true },
    { id: "h2", name: "UTI Nifty 50 Index Fund", kind: "mutual_fund", variant: "Direct · Growth", group: "Index fund", value: 298500, included: true },
    { id: "h3", name: "Axis Small Cap Fund", kind: "mutual_fund", variant: "Direct · Growth", group: "Small cap", value: 176250, included: true },
    { id: "h4", name: "ICICI Prudential Corporate Bond Fund", kind: "mutual_fund", variant: "Direct · Growth", group: "Corporate bond", value: 150000, included: true },
    { id: "h5", name: "HDFC Bank Ltd", kind: "stock", variant: "", group: "Banks", value: 96800, included: true },
    { id: "h6", name: "Infosys Ltd", kind: "stock", variant: "", group: "IT services", value: 71350, included: true },
    { id: "h7", name: "Nippon India ETF Gold BeES", kind: "etf", variant: "", group: "Gold", value: 54000, included: true },
  ],
  unmatched: [
    {
      id: "u1",
      raw: "SBI SMALL CAP FUND - REGULAR",
      value: 88400,
      reason: "plan_or_option_missing",
      candidates: [
        { name: "SBI Small Cap Fund", kind: "mutual_fund", variant: "Regular · Growth", group: "Small cap" },
        { name: "SBI Small Cap Fund", kind: "mutual_fund", variant: "Regular · IDCW", group: "Small cap" },
      ],
    },
    {
      id: "u2",
      raw: "XYZ OLD SCHEME (MERGED)",
      value: 12000,
      reason: "no_match",
      candidates: [],
    },
  ],
};

export function createDemoCasService(): CasService {
  return {
    async parse(_file, password) {
      await new Promise((r) => setTimeout(r, 1200));
      if (password.trim().toLowerCase() === "wrong") throw new CasError("WRONG_PASSWORD");
      if (password.trim().toLowerCase() === "empty") throw new CasError("EMPTY");
      return structuredClone(SAMPLE_CAS);
    },
  };
}
