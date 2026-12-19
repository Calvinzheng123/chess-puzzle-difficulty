import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { Chess } from "chess.js";
const lines = readFileSync("../fixtures/demo.csv", "utf8")
  .trim()
  .split("\n")
  .slice(1)
  .map((r) => r.split(","));
test("practice and analysis", async ({ page }) => {
  page.on("pageerror", (e) => console.error(e));
  await page.goto("/");
  await expect(page.getByText("Find the best move")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: "test-results/training.png" });
  const nav = (text: string) => page.locator("nav").getByText(text).click();
  await nav("Dashboard");
  await page.waitForTimeout(600);
  await page.screenshot({ path: "test-results/dashboard.png" });
  await nav("Review");
  await expect(page.getByText("Due now")).toBeVisible();
  await page.getByText("Start review").click();
  await expect(page.getByText("Scheduled review.")).toBeVisible();
  await nav("Settings");
  await page.getByLabel("Profile", { exact: true }).selectOption("new");
  await page.getByLabel("Player name").fill("Tester");
  await page.getByText("Save & train").click();
  await expect(page.locator("header")).toContainText("Real practice");
  await expect(page.getByText("Find the best move")).toBeVisible();
  const puzzle = async () => lines.find((r) => "#" + r[0] === puzzleID)!;
  let puzzleID = await page.locator(".bar span").first().innerText();
  const moves = (await puzzle())[2].split(" ");
  const play = async (m: string) => {
    await page.locator('[data-square="' + m.slice(0, 2) + '"]').click();
    await expect(page.locator(".board")).toHaveAttribute(
      "data-selected",
      m.slice(0, 2),
    );
    await page.locator('[data-square="' + m.slice(2, 4) + '"]').click();
    if (m.length === 5) await page.getByText("Queen", { exact: true }).click();
  };
  for (let i = 1; i < moves.length; i += 2) {
    const pending = page.waitForResponse((r) => r.url().endsWith("/moves"), {
      timeout: 5000,
    });
    await play(moves[i]);
    expect((await pending).ok()).toBeTruthy();
    await page.waitForTimeout(300);
  }
  await expect(page.getByText("Puzzle solved")).toBeVisible();
  await page.getByLabel("Next move").click();
  await page.getByLabel("Previous move").click();
  await page.getByText("Next puzzle").click();
  await expect(page.getByText("Find the best move")).toBeVisible();
  puzzleID = await page.locator(".bar span").first().innerText();
  const row = await puzzle();
  const board = new Chess(row[1]);
  board.move(row[2].split(" ")[0]);
  const wrong = board
    .moves({ verbose: true })
    .find((m) => !m.san.includes("#") && m.lan !== row[2].split(" ")[1])!;
  await play(wrong.lan);
  await expect(page.getByText("Incorrect move")).toBeVisible();
  await nav("Dashboard");
  await expect(page.locator(".tiles article").nth(1)).toContainText("2");
  await nav("Recommendations");
  for (const alg of [
    "rating",
    "history",
    "target",
    "personalized",
    "hybrid",
    "mmr",
  ]) {
    await page.getByLabel("Algorithm").selectOption(alg);
    await expect(page.locator("article").nth(1)).toBeVisible();
  }
  await nav("Model Insights");
  await expect(page.getByText("Experiment reports")).toBeVisible();
});
test("mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByText("Find the best move")).toBeVisible();
  await page.screenshot({ path: "test-results/mobile.png" });
  for (const name of [
    "Dashboard",
    "Review",
    "Recommendations",
    "Settings",
    "Model Insights",
  ]) {
    await page.getByLabel("Menu", { exact: true }).click();
    await page.locator("nav").getByText(name).click();
    await page.waitForTimeout(200);
    expect(
      await page.evaluate(() => document.body.scrollWidth),
    ).toBeLessThanOrEqual(390);
  }
});

test("completed history and board calculation", async ({ page }) => {
  await page.goto("/");
  const nav = (name: string) =>
    page.locator("nav").getByText(name, { exact: true }).click();
  await nav("Settings");
  await page.getByLabel("Profile", { exact: true }).selectOption("new");
  await page.getByLabel("Player name").fill("Archive");
  await page.getByText("Save & train").click();
  await expect(page.locator("header")).toContainText("Real practice");
  await nav("Connected Accounts");
  await page
    .getByPlaceholder(/Drop a PGN/)
    .fill(
      '[White "Sample"]\n[Black "Other"]\n[Result "0-1"]\n\n1. f3 e5 2. g4 Qh4# 0-1',
    );
  await page.getByLabel("My color").selectOption("White");
  const response = page.waitForResponse((r) => r.url().endsWith("/pgn"));
  await page.getByText("Import PGN").click();
  expect((await (await response).json()).imported).toBe(1);
  await nav("My Games");
  await page.getByRole("button", { name: /Sample/ }).click();
  await page.getByText("Next move").click();
  await expect(page.getByText(/1\/4/)).toBeVisible();
  if (process.env.TEST_ENGINE) {
    await page.getByText("Analyze with Stockfish").click();
    await page.getByRole("button", { name: /g4 · blunder/ }).click();
    const bar = page.getByLabel("Go to ply 3");
    await expect(bar).toHaveAttribute("aria-pressed", "true");
    await page.getByLabel("Go to ply 1").click();
    await bar.click();
    await expect(page.getByText(/−M1/).first()).toBeVisible();
    await page.screenshot({ path: "test-results/history.png" });
  }
  await nav("Tactical Profile");
  await expect(page.getByText("Daily practice plan")).toBeVisible();
  await page.getByText("Train objective").click();
  await expect(
    page.getByText("Find the best move", { exact: true }),
  ).toBeVisible();
  await nav("Calculation");
  const start = page.waitForResponse(
    (r) =>
      r.url().endsWith("/calculations/Archive") &&
      r.request().method() === "POST",
  );
  await page.getByText("Start calculation").click();
  const fen = (await (await start).json()).fen;
  const chess = new Chess(fen);
  const puzzle = lines.find((r) => {
    let b = new Chess(r[1]);
    b.move(r[2].split(" ")[0]);
    return b.fen() === chess.fen();
  })!;
  const moves = puzzle[2].split(" ").slice(1);
  const square = (name: string) =>
    page.locator('.studyboard [data-square="' + name + '"]');
  const submit = page.getByText("Submit variation");
  await expect(submit).toBeDisabled();
  async function play(m: string, drag = false) {
    const from = square(m.slice(0, 2)),
      to = square(m.slice(2, 4));
    if (drag) {
      const a = (await from.boundingBox())!,
        b = (await to.boundingBox())!;
      await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2);
      await page.mouse.down();
      await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, {
        steps: 12,
      });
      await page.mouse.up();
    } else {
      await from.click();
      await to.click();
    }
    if (m.length === 5) {
      const name = ["Queen", "Rook", "Bishop", "Knight"]["qrbn".indexOf(m[4])];
      await page.getByRole("button", { name, exact: true }).click();
    }
  }
  await play(moves[0], true);
  await expect(submit).toBeEnabled();
  await page.getByText("Undo move", { exact: true }).click();
  await expect(submit).toBeDisabled();
  await play(moves[0]);
  await page.getByText("Reset board", { exact: true }).click();
  await expect(submit).toBeDisabled();
  for (const m of moves) await play(m);
  await page.screenshot({ path: "test-results/calculation.png" });
  await page.getByText("Submit variation").click();
  await expect(
    page.getByRole("heading", { name: "Reference matched" }),
  ).toBeVisible();
  await page.getByRole("button", { name: /Reference ·/ }).click();
  await page.getByText("Next move").click();
});

test("narrow plan controls, menu focus and history", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await expect(page.getByText("Find the best move")).toBeVisible();
  const menu = page.getByRole("button", { name: "Menu", exact: true });
  await menu.click();
  await expect(page.locator("nav button.active")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  async function open(n: string) {
    await menu.click();
    await page
      .locator("nav")
      .getByRole("button", { name: n, exact: true })
      .click();
  }
  await open("Settings");
  await page.getByLabel("Profile", { exact: true }).selectOption("new");
  await page.getByLabel("Player name").fill("TournamentFixture");
  await page.getByText("Save & train").click();
  await expect(page.getByText("Find the best move")).toBeVisible();
  await open("Training Plan");
  await page.getByLabel("Tournament name").fill("LongEvent".repeat(10));
  await page
    .getByLabel("Tournament date")
    .fill(new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10));
  await page.getByLabel("Time control").fill("90 + 30");
  await page.getByText("Create plan").click();
  await expect(page.getByText(/sessions marked complete/)).toBeVisible();
  await page.getByText("Mark done").first().click();
  await expect(page.getByText(/1 session marked complete/)).toBeVisible();
  await page.getByRole("button", { name: "Rest", exact: true }).first().click();
  await expect(page.getByText("Planned recovery")).toBeVisible();
  await page.screenshot({ path: "test-results/plan-narrow.png" });
  expect(await page.evaluate(() => document.body.scrollWidth)).toBe(375);
  await open("Dashboard");
  await page.goBack();
  await expect(page.locator("h1")).toHaveText("Training Plan");
  await page.reload();
  await expect(page.getByText("Planned recovery")).toBeVisible();
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.getByLabel("Toggle sidebar").click();
  await page.reload();
  await expect(page.getByLabel("Toggle sidebar")).toHaveAttribute(
    "aria-expanded",
    "false",
  );
});
