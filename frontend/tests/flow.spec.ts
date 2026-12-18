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
  await page.screenshot({ path: "../docs/training.png" });
  const nav = (text: string) => page.locator("nav").getByText(text).click();
  await nav("Dashboard");
  await page.waitForTimeout(600);
  await page.screenshot({ path: "../docs/dashboard.png" });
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
  await page.screenshot({ path: "../docs/mobile.png" });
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
