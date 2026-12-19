import { Calculation } from "./Calculation";
import { Tactical } from "./Tactical";
import { MyGames } from "./MyGames";
import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import { Accounts } from "./Accounts";
import { Link2 } from "lucide-react";
import { Chess, type Square } from "chess.js";
import { Chessboard } from "react-chessboard";
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  ChartNoAxesCombined,
  Clock3,
  History,
  Lightbulb,
  LayoutDashboard,
  PanelLeft,
  Settings2,
  SkipForward,
  Sparkles,
  Target,
  Compass,
  ChevronDown,
} from "lucide-react";
import {
  api,
  initial,
  pct,
  names,
  modes,
  clock,
  date,
  type Game,
  type Rec,
  type Result,
  type Settings,
  type Review,
  type Stats,
} from "./client";
import { Dashboard, Preferences, Explorer, Insights, Reviews } from "./pages";
import "@fontsource-variable/inter";
import "./style.css";

const pages = [
  "Train",
  "Dashboard",
  "Review",
  "Recommendations",
  "Model Insights",
  "Settings",
  "Connected Accounts",
  "My Games",
  "Tactical Profile",
  "Calculation",
];
const icons = [
  Target,
  LayoutDashboard,
  History,
  Compass,
  ChartNoAxesCombined,
  Settings2,
  Link2,
  History,
  Target,
  Compass,
];
function Timer({ start }: { start: string }) {
  const [time, set] = useState(Date.now);
  useEffect(() => {
    const id = setInterval(() => set(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  return <>{clock(Math.max(0, (time - Date.parse(start)) / 1000))}</>;
}
function App() {
  const [s, save] = useState<Settings>(
    () => JSON.parse(localStorage.getItem("sense") || "null") || initial,
  );
  const [page, nav] = useState(0),
    [menu, toggle] = useState(false),
    [session, setSession] = useState("");
  const [g, setGame] = useState<Game>(),
    [rec, setRec] = useState<Rec>(),
    [result, finish] = useState<Result>(),
    [stats, update] = useState<Stats>(),
    [reviews, review] = useState<Review[]>([]);
  const [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [selected, select] = useState(""),
    [promotion, promote] = useState(""),
    [progress, track] = useState<boolean[]>([]),
    [step, replay] = useState(0);
  const generation = useRef(0);
  const root = "/users/" + s.player;
  const route = (p: string) => root + "/" + p + "?source=" + s.source;
  async function refresh() {
    const [data, list] = await Promise.all([
      api<Stats>(route("statistics")),
      api<Review[]>(route("reviews")),
    ]);
    update(data);
    review(list);
  }
  const get = (algorithm: string, analysis = true, sid = session) =>
    api<Rec[]>(
      route("recommendations") +
        "&" +
        new URLSearchParams({
          session: sid,
          objective: s.objective || "balanced",
          algorithm,
          mode: analysis ? "adaptive" : s.mode,
          target: String(s.target),
          diversity: String(s.diversity),
          exploration: String(s.exploration),
          spaced: String(s.spaced),
          analysis: String(analysis),
          dynamic: String(!s.batch),
        }),
    );
  useEffect(() => {
    if (g && page === 0 && g.status === "playing")
      api("/attempts/" + g.id + "/display", {}).catch((e) => fail(e.message));
  }, [g?.id, page]);
  const queue = useRef<Rec[]>([]);
  async function next(sid = session) {
    wait(true);
    fail("");
    finish(undefined);
    replay(0);
    select("");
    promote("");
    setGame(undefined);
    setRec(undefined);
    try {
      if (!queue.current.length) queue.current = await get("mmr", false, sid);
      const row = queue.current.shift();
      if (row) {
        const attempt = await api<Game>("/attempts", {
          impression: row.impression,
        });
        setRec(row);
        setGame(attempt);
      }
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    let token = ++generation.current;
    wait(true);
    queue.current = [];
    track([]);
    update(undefined);
    review([]);
    setGame(undefined);
    api<{ id: string }>("/sessions", s)
      .then(async (r) => {
        if (generation.current !== token) return;
        setSession(r.id);
        await refresh();
        await next(r.id);
      })
      .catch((e) => {
        fail(String(e));
        wait(false);
      });
  }, [s]);
  function apply(newS: Settings) {
    localStorage.setItem("sense", JSON.stringify(newS));
    // Clear the old board in the same render that changes the profile.
    setGame(undefined);
    setRec(undefined);
    finish(undefined);
    wait(true);
    save({ ...newS });
    nav(0);
  }
  async function play(uci: string) {
    if (!g || busy || g.status !== "playing") return;
    wait(true);
    fail("");
    select("");
    promote("");
    try {
      const res = await api<Game>(
        "/attempts/" + g.id + (uci === "hint" ? "/hints" : "/moves"),
        { request_id: crypto.randomUUID(), ply: g.ply, uci },
      );
      setGame(res);
      if (res.status !== "playing") {
        const review = await api<Result>("/attempts/" + g.id + "/review");
        finish(review);
        if (res.status !== "skipped")
          track((p) => [...p, res.status === "solved"]);
        await refresh();
      }
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const fen = result?.frames[step] || g?.fen;
  const board = fen ? new Chess(fen) : undefined;
  const white = (result?.frames[0] || g?.fen)?.split(" ")[1] === "w";
  const styles: Record<string, React.CSSProperties> = {};
  const last = result ? result.solution[step - 1] : g?.last;
  if (last && last !== "skip")
    for (const sq of [last.slice(0, 2), last.slice(2, 4)])
      styles[sq] = { boxShadow: "inset 0 0 0 90px #f9df5680" };
  if (g?.hint && !result)
    styles[g.hint] = { boxShadow: "inset 0 0 0 5px #facc15" };
  if (selected && board) {
    styles[selected] = { backgroundColor: "#f2ca67" };
    for (const m of board.moves({ square: selected as Square, verbose: true }))
      styles[m.to] = {
        backgroundImage:
          "radial-gradient(circle,#0c262968 20%, transparent 22%)",
      };
  }
  function move(from: string, to: string) {
    if (!board || busy || result) return false;
    const legal = board
      .moves({ square: from as Square, verbose: true })
      .find((m) => m.to === to);
    if (!legal) return false;
    if (legal.promotion) promote(from + to);
    else play(from + to);
    return true;
  }
  const n = progress.length % 10;
  const due = reviews.filter((r) => r.due).length;
  const solved = g?.status === "solved";
  return (
    <div className="shell">
      {menu && <div className="shade" onClick={() => toggle(false)} />}
      <aside className={menu ? "open" : ""}>
        <div className="logo">
          <svg width="34" height="38" viewBox="0 0 36 38" fill="currentColor">
            <path d="M7 33h25v4H5zM9 30c0-7 6-10 11-14l-1-3-5 5-7 3-5-5L14 4V0l6 4c11 1 14 12 11 26H18l6-9-11 9z" />
            <circle cx="14" cy="10" r="1.8" fill="#10151C" />
          </svg>
          ChessSense
        </div>
        <nav>
          {pages.map((p, i) => {
            const Icon = icons[i];
            return (
              <button
                key={p}
                className={page === i ? "active" : ""}
                disabled={busy}
                onClick={() => {
                  nav(i);
                  toggle(false);
                }}
              >
                <Icon />
                {p}
                {i === 2 && due > 0 && <small>{due}</small>}
              </button>
            );
          })}
        </nav>
        <button
          className="person"
          disabled={busy}
          onClick={() => {
            nav(5);
            toggle(false);
          }}
        >
          <b>{s.player[0].toUpperCase()}</b>
          <span>
            {s.player}
            <small>
              {s.source === "simulated" ? "Synthetic demo" : "Real practice"}
            </small>
          </span>
          <Settings2 />
        </button>
      </aside>
      <main>
        <header>
          <div className="flex items-center gap-3">
            <button
              className="hamb"
              aria-label="Menu"
              onClick={() => toggle(true)}
            >
              <PanelLeft />
            </button>
            <h1>{pages[page]}</h1>
          </div>
          <div className="flex items-center gap-4">
            <small className="source">
              {s.source === "simulated" ? "Synthetic demo" : "Real practice"}
            </small>
            <button className="account" disabled={busy} onClick={() => nav(5)}>
              {s.player} <ChevronDown />
            </button>
          </div>
        </header>
        {error && (
          <div role="alert">
            {error} <button onClick={() => location.reload()}>Reload</button>
          </div>
        )}
        {page === 0 ? (
          <section className="training">
            {g && rec && fen ? (
              <>
                <div className="boardcolumn">
                  <div className="bar">
                    <b className="flex items-center gap-2">
                      <i className={white ? "white" : "black"} />
                      {white ? "White" : "Black"} to move
                    </b>
                    <span>#{rec.id}</span>
                  </div>
                  <div className="board" data-selected={selected}>
                    <Chessboard
                      options={{
                        position: fen,
                        boardOrientation: white ? "white" : "black",
                        animationDurationInMs: 160,
                        allowDragging: !busy && !result,
                        lightSquareStyle: { backgroundColor: "#e6ecdc" },
                        darkSquareStyle: { backgroundColor: "#729889" },
                        squareStyles: styles,
                        onPieceDrop: ({ sourceSquare, targetSquare }) =>
                          !!targetSquare && move(sourceSquare, targetSquare),
                        onSquareClick: ({ square }) => {
                          if (result || busy) return;
                          if (selected && move(selected, square)) return;
                          select(
                            selected !== square &&
                              board?.get(square as Square)?.color ===
                                board?.turn()
                              ? square
                              : "",
                          );
                        },
                      }}
                    />
                    {promotion && (
                      <article className="promote">
                        Promote to{" "}
                        {["q", "r", "b", "n"].map((p, i) => (
                          <button key={p} onClick={() => play(promotion + p)}>
                            {["Queen", "Rook", "Bishop", "Knight"][i]}
                          </button>
                        ))}
                      </article>
                    )}
                  </div>
                  <div className="bar caption">
                    <span>
                      {result
                        ? "Recorded solution"
                        : "Drag a piece or select two squares"}
                    </span>
                    <span>
                      {g.status === "playing" ? "Your turn" : "Finished"}
                    </span>
                  </div>
                </div>
                <div className="side">
                  <div className="mode">
                    <select
                      disabled={busy}
                      value={s.mode}
                      aria-label="Training mode"
                      onChange={(e) => apply({ ...s, mode: e.target.value })}
                    >
                      {modes.map((m) => (
                        <option key={m} value={m}>
                          {names[m]}
                        </option>
                      ))}
                    </select>
                  </div>
                  <article>
                    <div className="line">
                      <div>
                        <small>Player rating</small>
                        <strong>
                          {Math.round(stats?.elo || s.rating)}{" "}
                          {result && (
                            <em>
                              {result.delta >= 0 ? "+" : ""}
                              {result.delta.toFixed(1)}
                            </em>
                          )}
                        </strong>
                      </div>
                      <div>
                        <small>Session</small>
                        <b>
                          {progress.filter(Boolean).length} / {progress.length}{" "}
                          solved
                        </b>
                      </div>
                    </div>
                    <div className="progress">
                      {Array.from({ length: 10 }, (_, i) => (
                        <i
                          key={i}
                          className={
                            i < n
                              ? progress[progress.length - n + i]
                                ? "yes"
                                : "no"
                              : i === n
                                ? "current"
                                : ""
                          }
                        />
                      ))}
                    </div>
                  </article>
                  <article>
                    <div className="line">
                      <h2>
                        {result
                          ? solved
                            ? "Puzzle solved"
                            : g.status === "skipped"
                              ? "Puzzle skipped"
                              : "Incorrect move"
                          : g.hint
                            ? "Highlighted your piece"
                            : g.ply > 1
                              ? "Correct. Keep going."
                              : "Find the best move"}
                      </h2>
                      <b className="timer">
                        <Clock3 />
                        {result ? (
                          clock(result.duration)
                        ) : (
                          <Timer start={g.started} />
                        )}
                      </b>
                    </div>
                    {(s.showRating || result) && (
                      <div className="line">
                        <span>Puzzle rating</span>
                        <b>{rec.rating}</b>
                      </div>
                    )}
                    {s.showProb && (
                      <div className="line">
                        <span>
                          {rec.version === "elo-v1"
                            ? "Elo solve estimate"
                            : "Predicted solve rate"}
                        </span>
                        <b>{pct(rec.probability)}</b>
                      </div>
                    )}
                    {result ? (
                      <>
                        <p>
                          {result.connection && (
                            <span>{result.connection} · </span>
                          )}
                          {result.themes.join(" · ")} · Review{" "}
                          {result.due ? date(result.due) : "not scheduled"}
                        </p>
                        <div className="line">
                          <button
                            aria-label="Previous move"
                            disabled={!step}
                            onClick={() => replay(step - 1)}
                          >
                            <ChevronLeft />
                          </button>
                          {step ? result.solution[step - 1] : "Start"} · {step}/
                          {result.solution.length}
                          <button
                            aria-label="Next move"
                            disabled={step === result.solution.length}
                            onClick={() => replay(step + 1)}
                          >
                            <ChevronRight />
                          </button>
                        </div>
                        <button
                          className="green full"
                          disabled={busy}
                          onClick={() => next()}
                        >
                          Next puzzle <ArrowRight />
                        </button>
                      </>
                    ) : (
                      <div className="actions">
                        <button
                          className="green"
                          disabled={busy}
                          onClick={() => play("hint")}
                        >
                          <Lightbulb />
                          Hint
                        </button>
                        <button disabled={busy} onClick={() => play("skip")}>
                          <SkipForward />
                          Skip
                        </button>
                      </div>
                    )}
                  </article>
                  <article className="reason">
                    <h3>
                      <Sparkles />
                      Why this puzzle?
                    </h3>
                    <p>{rec.reason}.</p>
                  </article>
                </div>
              </>
            ) : (
              <article>
                {busy
                  ? "Preparing your next puzzle…"
                  : "No eligible puzzles in this mode."}
                {!busy && (
                  <button onClick={() => nav(5)}>Change settings</button>
                )}
              </article>
            )}
          </section>
        ) : (
          <section className="pages">
            {page === 1 && stats && <Dashboard stats={stats} />}
            {page === 2 && stats && (
              <Reviews
                stats={stats}
                rows={reviews}
                go={() => apply({ ...s, mode: "review" })}
              />
            )}
            {page === 3 && <Explorer get={get} />}
            {page === 4 && <Insights />}
            {page === 9 && (
              <Calculation
                key={s.player + s.source}
                player={s.player}
                source={s.source}
              />
            )}
            {page === 8 &&
              (s.source === "real" ? (
                <Tactical
                  key={s.player}
                  root={"/history/" + s.player}
                  start={(mode, objective) => apply({ ...s, mode, objective })}
                />
              ) : (
                <article>Create a real profile in Settings first.</article>
              ))}
            {page === 7 &&
              (s.source === "real" ? (
                <MyGames
                  key={s.player}
                  root={"/history/" + s.player + "/games"}
                />
              ) : (
                <article>Create a real profile in Settings first.</article>
              ))}
            {page === 6 &&
              (s.source === "real" ? (
                <Accounts key={s.player} root={"/history/" + s.player} />
              ) : (
                <article>
                  Create a real profile in Settings to import personal games.
                  Demo activity stays separate.
                </article>
              ))}
            {page === 5 && <Preferences config={s} apply={apply} />}
          </section>
        )}
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
