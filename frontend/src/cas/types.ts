/** What the CAS parser returns to the browser. Mirrors backend/conifer/ingest/cas.py. */
export type AssetKind = "mutual_fund" | "stock" | "etf";

export interface Holding {
  id: string;
  isin?: string;
  name: string;
  kind: AssetKind;
  /** e.g. "Direct · Growth" for funds; empty for stocks. */
  variant: string;
  /** Fund category or NSE industry, used for the sector breakdown. */
  group: string;
  value: number;
  included: boolean;
}

/** A line we couldn't match to one instrument. The user picks from the candidates or drops it. */
export interface UnmatchedLine {
  id: string;
  raw: string;
  value: number;
  reason: "plan_or_option_missing" | "no_match";
  candidates: Omit<Holding, "value" | "included" | "id">[];
}

/** Lines we read but leave out of the analysis, such as bonds and NPS. */
export interface SkippedGroup {
  kind: "bond" | "nps" | "other";
  count: number;
  value: number;
}

export interface ParsedCas {
  holdings: Holding[];
  unmatched: UnmatchedLine[];
  statementDate: string;
  source?: string;
  skipped?: SkippedGroup[];
  warnings?: string[];
}

export type CasErrorKind =
  | "WRONG_PASSWORD" | "UNSUPPORTED" | "EMPTY" | "UNREADABLE" | "NOT_PDF" | "TOO_LARGE" | "SESSION" | "NETWORK";

export class CasError extends Error {
  constructor(public kind: CasErrorKind) {
    super(kind);
  }
}

export const CAS_ERROR_TEXT: Record<CasErrorKind, { title: string; help: string }> = {
  WRONG_PASSWORD: {
    title: "That password didn't open the file",
    help: "For a CAS from CAMS or KFintech, use the password you chose when you requested it. For the monthly NSDL or CDSL statement, use your PAN in capital letters.",
  },
  UNSUPPORTED: {
    title: "This doesn't look like a CAS",
    help: "Upload the Consolidated Account Statement PDF, not a fund factsheet or a single-folio statement. You can also enter your holdings by hand.",
  },
  EMPTY: {
    title: "We didn't find any holdings in this statement",
    help: "If you requested a CAS from CAMS or KFintech, choose the Detailed statement. Or enter your holdings by hand.",
  },
  UNREADABLE: {
    title: "We couldn't read this file",
    help: "Download the statement again from the email and try once more. If it still fails, enter your holdings by hand.",
  },
  NOT_PDF: { title: "Please choose a PDF file", help: "Your CAS arrives as a PDF attached to the email." },
  TOO_LARGE: { title: "This file is larger than 10 MB", help: "A CAS is usually well under 1 MB. Check you picked the right file." },
  SESSION: { title: "Your session has ended", help: "Log in again, then upload the statement once more." },
  NETWORK: { title: "We couldn't reach Conifer", help: "Check your connection and try again in a minute." },
};

export const MAX_CAS_BYTES = 10 * 1024 * 1024;

export interface CasService {
  parse(file: File, password: string): Promise<ParsedCas>;
}

/** Checks that need no server: run before uploading anything. */
export function precheck(file: File): CasErrorKind | null {
  const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
  if (!isPdf) return "NOT_PDF";
  if (file.size > MAX_CAS_BYTES) return "TOO_LARGE";
  return null;
}
