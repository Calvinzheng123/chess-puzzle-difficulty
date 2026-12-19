export type Profile = { player: string; source: string; rating: number };
export type Settings = Profile & {
  theme?: string;
  objective?: string;
  batch?: boolean;
  target: number;
  mode: string;
  diversity: number;
  exploration: number;
  spaced: boolean;
  showRating: boolean;
  showProb: boolean;
};
export type Game = {
  id: string;
  fen: string;
  ply: number;
  last: string;
  status: string;
  started: string;
  hint?: string;
};
export type Rec = {
  version: string;
  id: string;
  impression: string;
  reason: string;
  rating: number;
  probability: number;
  position: number;
  analysis?: {
    themes: string[];
    score: number;
    weights?: Record<string, { game: number; puzzles: number; prior: number }>;
    components: Record<string, number>;
    sources: string[];
    version: string;
  };
};
export type Result = {
  connection?: string;
  rating: number;
  themes: string[];
  frames: string[];
  solution: string[];
  due: string;
  delta: number;
  duration: number;
};
export type Review = {
  puzzle: string;
  due: boolean;
  total: number;
  next_at: string;
  outcome: string;
};
export type Event = {
  puzzle: string;
  puzzle_rating: number;
  solved: number;
  duration: number | null;
  elo_after: number;
  attempted_at: string;
};
export type Stats = {
  history: Event[];
  elo: number;
  skills: Record<string, { elo: number; attempts: number; solved: number }>;
};
export const pct = (p: number) => Math.round(100 * p) + "%";
export const date = (d: string) =>
  new Date(d).toLocaleDateString(undefined, { month: "short", day: "numeric" });
export const clock = (s: number) =>
  Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
export async function api<T>(url: string, body?: object): Promise<T> {
  const r = await fetch(
    "/api" + url,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (!r.ok) {
    const err = await r.json();
    throw Error(
      typeof err.detail === "string"
        ? err.detail
        : "Check your settings and try again",
    );
  }
  return r.json();
}
export const initial: Settings = {
  player: "demo",
  source: "simulated",
  rating: 1500,
  target: 0.7,
  mode: "adaptive",
  diversity: 0.25,
  exploration: 1,
  spaced: true,
  showRating: true,
  showProb: false,
};
export const modes = [
  "adaptive",
  "weakness",
  "review",
  "challenge",
  "exploration",
];
export const algorithms = [
  "rating",
  "history",
  "target",
  "personalized",
  "hybrid",
  "mmr",
];
export const names: Record<string, string> = {
  rating: "Rating baseline",
  history: "History baseline",
  target: "Target Elo",
  personalized: "Personalized",
  hybrid: "Hybrid",
  mmr: "Hybrid + MMR",
  adaptive: "Adaptive training",
  weakness: "Weakness practice",
  review: "Due reviews",
  challenge: "Challenge",
  exploration: "Exploration",
};
