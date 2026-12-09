/**
 * Sends the CAS to the Conifer API (POST /v1/cas) and returns holdings. The file and password
 * go only to our API over HTTPS; nothing is kept in the browser after the call.
 */
import { CasError, type CasErrorKind, type CasService, type ParsedCas } from "./types";

const KNOWN: CasErrorKind[] = ["WRONG_PASSWORD", "UNSUPPORTED", "EMPTY", "UNREADABLE", "TOO_LARGE"];

export function createHttpCasService(
  baseUrl: string,
  getToken: () => Promise<string | null>,
  fetchImpl: typeof fetch = (...a) => fetch(...a),
): CasService {
  return {
    async parse(file, password) {
      const token = await getToken();
      if (!token) throw new CasError("SESSION");
      const body = new FormData();
      body.append("file", file);
      body.append("password", password);
      let res: Response;
      try {
        res = await fetchImpl(`${baseUrl.replace(/\/$/, "")}/v1/cas`, {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
          body,
        });
      } catch {
        throw new CasError("NETWORK");
      }
      if (res.status === 401) throw new CasError("SESSION");
      if (res.status === 422) {
        const kind = (await res.json().catch(() => null))?.detail?.error;
        throw new CasError(KNOWN.includes(kind) ? kind : "UNREADABLE");
      }
      if (!res.ok) throw new CasError("NETWORK");
      return (await res.json()) as ParsedCas;
    },
  };
}
