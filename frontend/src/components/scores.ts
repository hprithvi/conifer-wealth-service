/**
 * The three diversification scores, 0 to 100, higher is always better. Shared by the
 * landing page, the report and the PDF so the wording never drifts from the engine.
 */
export const SCORES = [
  {
    key: "spread",
    name: "Spread",
    question: "Is your money split across many holdings, or piled into a few?",
    formula: "100 × (1 − sum of squared weights)",
    reading: "One holding scores 0. Four equal holdings score 75; ten equal holdings score 90.",
    analogy: "How many baskets your eggs are in.",
  },
  {
    key: "independence",
    name: "Independence",
    question: "Do your holdings rise and fall on different days, or all together?",
    formula: "100 × (1 − weighted average correlation between holdings), capped at 100",
    reading: "Holdings that move in lockstep score 0; holdings that move unrelated to each other score 100.",
    analogy: "Whether the baskets sit on different tables, so one bump doesn't knock them all over.",
  },
  {
    key: "offset",
    name: "Offset",
    question: "How much of your holdings' ups and downs cancel each other out?",
    formula: "100 × (1 − portfolio volatility ÷ weighted average volatility of the holdings)",
    reading: "0 means no cancelling at all. 30 means the portfolio swings 30% less than its parts do on their own.",
    analogy: "Noise-cancelling headphones: the more the waves cancel, the calmer the ride.",
  },
] as const;
