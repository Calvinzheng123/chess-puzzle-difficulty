import { useEffect, useState } from "react";
import { Chessboard } from "react-chessboard";
import { api } from "./client";
type Exercise = { fen: string; id: string; started: string; seconds: number };
type Line = { frames: string[]; san: string[] };
type Grade = {
  checks?: (boolean | null)[];
  alternative: boolean | null;
  date?: string;
  first: boolean | null;
  verdict: string;
  depth: number;
  prefix: number;
  defense: boolean | null;
  credit: number;
  submitted: Line;
  reference: Line;
  elapsed: number;
  overtime: boolean;
  estimate: string | null;
  accurate: boolean | null;
  evaluation: string;
  delta: number | null;
  lines: { cp: number; line: string[] }[];
  history?: {
    id: number;
    played: string;
    phase: string;
    platform: string;
    category: string;
  };
  themes?: string[];
};
function describe(x: boolean | null) {
  return x === null ? "ungraded" : x ? "yes" : "no";
}
function Clock({ x }: { x: Exercise }) {
  const [now, tick] = useState(Date.now);
  useEffect(() => {
    let id = setInterval(() => tick(Date.now()), 500);
    return () => clearInterval(id);
  }, []);
  const elapsed = Math.max(0, Math.floor((now - Date.parse(x.started)) / 1000));
  return (
    <h3>
      {x.seconds
        ? elapsed >= x.seconds
          ? "Time reached · finish your line"
          : x.seconds - elapsed + " s left"
        : elapsed + " s"}
    </h3>
  );
}
export function Calculation({
  preset = "line",
  player,
  source,
}: {
  preset?: string;
  player: string;
  source: string;
}) {
  const root = "/calculations/" + player;
  const [exercise, set] = useState<Exercise>(),
    [result, grade] = useState<Grade>(),
    [past, list] = useState<Grade[]>([]),
    [mode, choose] = useState(preset),
    [seconds, time] = useState(180),
    [line, type] = useState(""),
    [evaluation, assess] = useState("unsure"),
    [error, fail] = useState(""),
    [busy, wait] = useState(false),
    [step, go] = useState(0),
    [ref, toggle] = useState(false);
  useEffect(() => {
    api<Grade[]>(root + "?source=" + source)
      .then(list)
      .catch((e) => fail(String(e)));
  }, [root, source, result]);
  async function run() {
    wait(true);
    fail("");
    try {
      if (exercise && !result) {
        grade(await api<Grade>(root + "/" + exercise.id, { line, evaluation }));
      } else {
        const next = await api<Exercise>(root, {
          source,
          seconds,
          weekly: mode === "weekly",
          mixed: mode === "mixed" || mode === "saved",
          saved: mode === "saved",
        });
        set(next);
        grade(undefined);
        type("");
        assess("unsure");
      }
      go(0);
      toggle(false);
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const frames = result
    ? (ref ? result.reference : result.submitted).frames
    : [];
  const fen = frames[step] || exercise?.fen;
  return (
    <article className="calculation">
      <h2>OTB calculation</h2>
      {(!exercise || result) && (
        <div className="controls">
          <select
            aria-label="Exercise type"
            value={mode}
            onChange={(e) => choose(e.target.value)}
          >
            {source === "real" && (
              <option value="weekly">Weekly assessment</option>
            )}
            <option value="line">Full variation</option>
            <option value="mixed">Find the Best Move</option>
            <option value="saved">Find the Best Move · saved</option>
          </select>
          <select
            aria-label="Time limit"
            value={seconds}
            onChange={(e) => time(Number(e.target.value))}
          >
            {[60, 180, 300, 600, 900, 0].map((v) => (
              <option key={v} value={v}>
                {v ? v / 60 + " min" : "Unlimited"}
              </option>
            ))}
          </select>
          <button className="green" disabled={busy} onClick={run}>
            Start calculation
          </button>
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      {fen && (
        <div className="study">
          <div className="studyboard">
            <Chessboard
              options={{
                position: fen,
                lightSquareStyle: { backgroundColor: "#e6ecdc" },
                darkSquareStyle: { backgroundColor: "#73998b" },
                boardOrientation:
                  (frames[0] || exercise?.fen)?.split(" ")[1] === "w"
                    ? "white"
                    : "black",
                allowDragging: false,
                allowDrawingArrows: false,
              }}
            />
          </div>
          <div style={{ flex: "1 1 250px" }}>
            {exercise && !result && (
              <>
                <Clock x={exercise} />
                <p>
                  {fen.split(" ")[1] === "w" ? "White" : "Black"} to move ·{" "}
                  {mode === "line" || mode === "weekly"
                    ? "Calculate both sides without moving pieces."
                    : "Choose one move."}
                </p>
                <textarea
                  aria-label="SAN variation"
                  placeholder="SAN for both sides, e.g. 1. e4 e5 2. Nf3"
                  value={line}
                  onChange={(e) => type(e.target.value)}
                />
                <p>Evaluate the starting position for the side to move</p>
                <select
                  aria-label="Position evaluation"
                  value={evaluation}
                  onChange={(e) => assess(e.target.value)}
                >
                  {["unsure", "winning", "equal", "losing"].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
                <button
                  className="green full"
                  disabled={busy || !line.trim()}
                  onClick={run}
                >
                  Submit variation
                </button>
              </>
            )}
            {result && (
              <>
                <h3>{result.verdict}</h3>
                <p className="notation">
                  {result.submitted.san.map((m, i) => (
                    <span
                      key={i}
                      className={
                        i < result.prefix
                          ? "match"
                          : result.checks?.[i] != null
                            ? result.checks[i]
                              ? "alternative"
                              : "miss"
                            : "unknown"
                      }
                    >
                      {m}{" "}
                    </span>
                  ))}
                </p>
                <p>
                  {result.prefix <
                  Math.min(result.depth, result.reference.san.length)
                    ? "First difference at ply " + (result.prefix + 1)
                    : "No difference in shared moves"}{" "}
                  · evaluation accuracy {describe(result.accurate)}
                </p>
                <p>
                  First move · {describe(result.first)} · prefix {result.prefix}{" "}
                  of {result.depth} submitted plies · defense{" "}
                  {describe(result.defense)}
                </p>
                <p>
                  {Math.round(result.elapsed)} s{" "}
                  {result.overtime && "· overtime"} · credit{" "}
                  {Math.round(result.credit * 100)}% · evaluation{" "}
                  {result.evaluation} / {result.estimate || "ungraded"}
                </p>
                <p>
                  Green matches · blue accepted · red outside tolerance · gray
                  ungraded.{" "}
                  {result.delta !== null &&
                    "Difference " + result.delta + " cp"}
                </p>
                {result.history && (
                  <p>
                    Your {result.history.platform} {result.history.category}{" "}
                    game #{result.history.id} · {result.history.phase} · you
                    played {result.history.played}
                  </p>
                )}
                <p>{result.themes?.join(" · ")}</p>
                <button
                  onClick={() => {
                    toggle(false);
                    go(0);
                  }}
                >
                  Your line · {result.submitted.san.join(" ")}
                </button>
                <button
                  onClick={() => {
                    toggle(true);
                    go(0);
                  }}
                >
                  Reference · {result.reference.san.join(" ")}
                </button>
                <p>
                  {ref ? "Reference" : "Your line"} · {step}/{frames.length - 1}
                </p>
                <button disabled={!step} onClick={() => go(step - 1)}>
                  Previous
                </button>
                <button
                  disabled={step >= frames.length - 1}
                  onClick={() => go(step + 1)}
                >
                  Next move
                </button>
                {result.lines.map((x) => (
                  <p key={x.line[0]}>
                    {x.cp} cp · {x.line.join(" ")}
                  </p>
                ))}
              </>
            )}
          </div>
        </div>
      )}
      {(!exercise || result) && past.length > 0 && (
        <>
          <h3>Recent calculations</h3>
          {past.map((g) => (
            <button
              key={g.date}
              onClick={() => {
                grade(g);
                go(0);
                toggle(false);
              }}
            >
              {g.date?.slice(0, 10)} · {g.verdict}
            </button>
          ))}
        </>
      )}
    </article>
  );
}
