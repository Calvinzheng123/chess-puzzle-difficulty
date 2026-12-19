import { expect, test } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";
import { initial } from "../src/client";
test.use({ hasTouch: true });
const catalog = readFileSync("../fixtures/demo.csv", "utf8")
  .trim()
  .split("\n")
  .slice(1)
  .map((l) => l.split(","));
for (const width of [1440, 390])
  test("visual practice " + width, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(String(r.status()) + " " + r.url());
    });
    await page.setViewportSize({ width, height: width === 390 ? 844 : 900 });
    const player = "Fixture" + width;
    await page.addInitScript(
      (x) => localStorage.setItem("sense", JSON.stringify(x)),
      { ...initial, player, source: "real" },
    );
    await page.goto("/");
    await expect(page.getByText("Find the best move")).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    const golden = "tests/visual-" + width + ".json";
    const update = process.env.UPDATE_VISUAL === "1";
    const baselines: Record<string, string> = update
      ? {}
      : JSON.parse(readFileSync(golden, "utf8"));
    async function capture(name: string) {
      await page.waitForTimeout(320);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
      for (const el of await page
        .locator(".board, .studyboard > div:first-child,.recharts-wrapper")
        .all()) {
        const box = await el.boundingBox();
        expect(box).toBeTruthy();
        expect(box!.x + box!.width).toBeLessThanOrEqual(width + 1);
        if (
          !(await el.evaluate((e) => e.classList.contains("recharts-wrapper")))
        )
          expect(Math.abs(box!.width - box!.height)).toBeLessThan(2);
      }
      const png = await page.screenshot({
        path: "test-results/" + width + "-" + name + ".png",
        animations: "disabled",
        mask: [page.locator(".timer,.calculation h3")],
      });
      // Average RGB in a small grid. Store only the grid, not sensitive browser images.
      const sample = await page.evaluate(
        async (src) => {
          const img = new Image();
          img.src = src;
          await img.decode();
          const c = document.createElement("canvas");
          c.width = 32;
          c.height = 24;
          const ctx = c.getContext("2d")!;
          ctx.imageSmoothingQuality = "high";
          ctx.drawImage(img, 0, 0, 32, 24);
          const pixels = ctx.getImageData(0, 0, 32, 24).data;
          return btoa(
            String.fromCharCode(...pixels.filter((_, i) => i % 4 !== 3)),
          );
        },
        "data:image/png;base64," + png.toString("base64"),
      );
      if (update) baselines[name] = sample;
      else {
        const a = Buffer.from(sample, "base64"),
          b = Buffer.from(baselines[name], "base64");
        const delta = Array.from(a, (v, i) => Math.abs(v - b[i]));
        expect(delta.reduce((s, v) => s + v, 0) / a.length, name).toBeLessThan(
          5,
        );
        expect(
          delta.filter((x) => x > 40).length / a.length,
          name,
        ).toBeLessThan(0.04);
      }
    }
    async function nav(name: string) {
      if (width === 390) await page.getByLabel("Menu", { exact: true }).tap();
      await page
        .locator("nav")
        .getByRole("button", { name, exact: true })
        .tap();
      await expect(page.locator("h1")).toHaveText(name);
    }
    await capture("training");
    await expect(page.getByRole("button", { name: "Hint" })).toBeInViewport();
    const id = await page.locator(".bar span").first().innerText();
    const moves = catalog.find((p) => "#" + p[0] === id)![2].split(" ");
    for (let i = 1; i < moves.length; i += 2) {
      const m = moves[i];
      await page.locator('[data-square="' + m.slice(0, 2) + '"]').tap();
      await page.locator('[data-square="' + m.slice(2, 4) + '"]').tap();
      if (m.length === 5) await page.getByText("Queen", { exact: true }).tap();
      await page.waitForTimeout(400);
    }
    await expect(page.getByText("Puzzle solved")).toBeVisible();
    await capture("complete");
    for (const n of ["Dashboard", "Review", "Settings", "Connected Accounts"]) {
      await nav(n);
      await capture(n);
    }
    await page
      .getByPlaceholder(/Drop a PGN/)
      .fill(
        '[White "Sample"]\n[Black "Other"]\n[Result "0-1"]\n\n1. f3 e5 2. g4 Qh4# 0-1',
      );
    await page.getByLabel("My color").selectOption("White");
    const response = page.waitForResponse((r) => r.url().endsWith("/pgn"));
    await page.getByText("Import PGN").tap();
    await response;
    await nav("My Games");
    const row = page.getByRole("button", { name: /Sample/ });
    await expect(row).toBeVisible();
    await capture("games");
    await row.tap();
    await page.getByText("Next move").tap();
    await page.keyboard.press("ArrowLeft");
    await capture("analysis");
    await nav("Tactical Profile");
    await capture("profile");
    await nav("Calculation");
    await page.getByText("Start calculation").tap();
    await expect(page.getByText("Undo move", { exact: true })).toBeDisabled();
    await capture("calculation");
    await nav("Training Plan");
    await capture("plan");
    await page.goBack();
    await expect(page.locator("h1")).toHaveText("Calculation");
    expect(errors).toEqual([]);
    if (update)
      writeFileSync(golden, JSON.stringify(baselines, null, 2) + "\n");
  });
