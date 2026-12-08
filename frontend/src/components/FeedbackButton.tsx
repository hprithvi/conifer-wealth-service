import { track } from "../analytics";
import { FEEDBACK_EMAIL } from "../config";

/** Opens the user's email app addressed to the feedback inbox; the address is also shown as text. */
export function FeedbackButton() {
  const href = `mailto:${FEEDBACK_EMAIL}?subject=${encodeURIComponent("Conifer feedback")}`;
  return (
    <a className="feedback" href={href} onClick={() => track("feedback_opened")}>
      Send feedback <span className="hint">({FEEDBACK_EMAIL})</span>
    </a>
  );
}
