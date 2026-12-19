import { useState, useEffect } from "react";
import { api } from "./client";
type Account = {
  id: string;
  platform: string;
  username: string;
  verified: number;
  last_sync: string;
  status: string;
  ratings: string;
  games: number;
  puzzles: number;
};
export function Accounts({ root }: { root: string }) {
  const [text, set] = useState(""),
    [aliases, names] = useState(""),
    [side, color] = useState(""),
    [category, kind] = useState("OTB classical"),
    [username, name] = useState(""),
    [platform, site] = useState("chess.com"),
    [consent, agree] = useState(false),
    [msg, note] = useState(""),
    [control, tc] = useState(""),
    [rated, rate] = useState(""),
    [range, period] = useState("Last 100 games"),
    [since, from] = useState(""),
    [until, to] = useState(""),
    [corrections, edit] = useState<Record<string, string>>({}),
    [data, load] = useState<{ accounts: Account[]; jobs: any[] }>({
      accounts: [],
      jobs: [],
    });
  const refresh = () =>
    api<typeof data>(root + "/accounts")
      .then(load)
      .catch((e) => note(e.message));
  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 3500);
    return () => clearInterval(id);
  }, [root]);
  async function send(path: string, body: object = {}) {
    try {
      note("Working…");
      const res = await api<any>(root + "/" + path, body);
      if (res.url) {
        location.assign(res.url);
        return;
      }
      note(
        path === "pgn"
          ? res.imported +
              " imported · " +
              res.skipped +
              " duplicates. " +
              res.errors.join(" ")
          : "Request accepted",
      );
      refresh();
    } catch (e) {
      note(String(e));
    }
  }
  const file = async (f?: File) => {
    if (f) set(await f.text());
  };
  const count = Number(range.split(" ")[1]);
  const options = {
    consent,
    category: control,
    rated: rated ? rated === "rated" : null,
    limit: range.includes("games") ? count : null,
    since: range.includes("days")
      ? new Date(Date.now() - count * 864e5).toISOString().slice(0, 10)
      : range === "Custom"
        ? since || null
        : null,
    until: range === "Custom" ? until || null : null,
    incremental: range === "New activity",
  };
  const remove = (id: string) =>
    confirm("Permanently delete this import and its analysis?") &&
    send("remove/" + id, { confirm: true });
  return (
    <>
      <div role="status">{msg}</div>
      <article>
        <h2>Tournament archive</h2>
        <p>Completed games only. Your original PGN stays on this computer.</p>
        <textarea
          placeholder="Drop a PGN file or paste games here"
          value={text}
          onChange={(e) => set(e.target.value)}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            file(e.dataTransfer.files[0]);
          }}
        />
        <input
          type="file"
          accept=".pgn,.txt"
          onChange={(e) => file(e.target.files?.[0])}
        />
        <div className="controls">
          <input
            aria-label="Player aliases, comma separated"
            title="Separate names with commas"
            placeholder="Player aliases"
            value={aliases}
            onChange={(e) => names(e.target.value)}
          />
          <select
            aria-label="My color"
            value={side}
            onChange={(e) => color(e.target.value)}
          >
            <option value="">Match aliases</option>
            <option>White</option>
            <option>Black</option>
          </select>
          <select
            aria-label="Game category"
            value={category}
            onChange={(e) => kind(e.target.value)}
          >
            {[
              "OTB classical",
              "OTB rapid",
              "OTB blitz",
              "Online rapid",
              "Online blitz",
              "Online classical",
              "Training game",
              "Other",
            ].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </div>
        <details>
          <summary>Correct metadata for this upload</summary>
          <div className="controls">
            {[
              "Event",
              "Date",
              "Site",
              "Round",
              "White",
              "Black",
              "WhiteElo",
              "BlackElo",
              "TimeControl",
              "ECO",
              "Opening",
              "Termination",
            ].map((k) => (
              <input
                key={k}
                placeholder={k}
                onChange={(e) => edit({ ...corrections, [k]: e.target.value })}
              />
            ))}
          </div>
        </details>
        <div className="controls">
          <button
            className="green"
            disabled={!text}
            onClick={() =>
              send("pgn", {
                text,
                aliases: aliases.split(","),
                category,
                side: side || null,
                corrections,
              })
            }
          >
            Import PGN
          </button>
          <button onClick={() => remove("pgn")}>Remove PGNs</button>
        </div>
      </article>
      <article>
        <h2>Connected accounts</h2>
        <p>
          ChessSense is independent and unaffiliated with Chess.com. Public
          imports do not verify ownership. Lichess authorization reads identity
          and puzzle history.
        </p>
        <label>
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => agree(e.target.checked)}
          />{" "}
          I consent to provider requests and local storage
        </label>
        <div className="controls">
          <select
            aria-label="Public platform"
            value={platform}
            onChange={(e) => site(e.target.value)}
          >
            <option>chess.com</option>
            <option>lichess</option>
          </select>
          <input
            placeholder="Public username"
            value={username}
            onChange={(e) => name(e.target.value)}
          />
          <button
            disabled={!consent || !username}
            onClick={() => send("public", { platform, username, consent })}
          >
            Add public profile
          </button>
          <button
            disabled={!consent}
            onClick={() => send("authorize", { consent })}
          >
            Connect Lichess
          </button>
        </div>
        <h3>Sync options</h3>
        <div className="controls">
          <select
            aria-label="Sync scope"
            value={range}
            onChange={(e) => period(e.target.value)}
          >
            {[
              "New activity",
              "Last 30 days",
              "Last 90 days",
              "Last 365 days",
              "Last 50 games",
              "Last 100 games",
              "Last 500 games",
              "Custom",
              "All",
            ].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
          {range === "Custom" && (
            <>
              <input
                aria-label="From"
                type="date"
                onChange={(e) => from(e.target.value)}
              />
              <input
                aria-label="Through"
                type="date"
                onChange={(e) => to(e.target.value)}
              />
            </>
          )}
          <select aria-label="Speed" onChange={(e) => tc(e.target.value)}>
            <option value="">All speeds</option>
            {["bullet", "blitz", "rapid", "daily", "classical"].map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <select
            aria-label="Rating status"
            onChange={(e) => rate(e.target.value)}
          >
            <option value="">Any rating status</option>
            <option>rated</option>
            <option>unrated</option>
          </select>
        </div>
        {data.accounts.map((a) => (
          <div key={a.id}>
            <b>
              {a.username} · {a.platform} ·{" "}
              {a.verified ? "OAuth verified" : "Public"}
            </b>
            <p>
              {a.status} · {a.games} games · {a.puzzles} puzzles ·{" "}
              {a.last_sync || "Never synced"}
            </p>
            <details>
              <summary>Provider ratings</summary>
              {Object.entries(
                JSON.parse(a.ratings) as Record<string, { rating?: number }>,
              ).map(([name, item]) =>
                item?.rating ? (
                  <p key={name}>
                    {name} · {item.rating}
                  </p>
                ) : null,
              )}
            </details>
            <div className="controls">
              {a.status === "disconnected" ? (
                <button onClick={() => remove(a.id)}>Delete imports</button>
              ) : (
                <>
                  <button
                    disabled={!consent || a.status === "running"}
                    onClick={() => send("sync/" + a.id, options)}
                  >
                    Sync now
                  </button>
                  <button onClick={() => send("disconnect/" + a.id)}>
                    Disconnect
                  </button>
                </>
              )}
            </div>
          </div>
        ))}
        {data.jobs.map((j) => (
          <p key={j.id}>
            {j.platform} · {j.status} · {j.imported} imported · {j.skipped}{" "}
            skipped {JSON.parse(j.errors).join(" ")}
          </p>
        ))}
      </article>
      <div className="controls">
        <a href={"/api" + root + "/export"} download="history.json">
          Export private data
        </a>
        <button
          onClick={() => {
            const n = Number(prompt("Days of imports to retain?"));
            if (n > 0 && confirm("Delete older imports now?"))
              send("retention", { days: n, confirm: true });
          }}
        >
          Retention
        </button>
      </div>
    </>
  );
}
