import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const API_BASE = process.env.RESEARCHBRIDGE_E2E_API ?? "http://127.0.0.1:8000";
const API_TOKEN = process.env.RESEARCHBRIDGE_E2E_TOKEN ?? "";
const SHOT_DIR = process.env.RB_SCREENSHOT_DIR ?? "";

const PAPER_TR_ID = "1841e8be-4c48-4a92-8eb1-02bee1cf1e15";
const PAPER_BERT_ID = "eda419d7-75e2-4dfa-8873-fdc26eef9174";

test.describe("ResearchBridge E2E, accessibility, and responsive screenshots", () => {
  test("offline E2E flow: search -> save -> summary -> ask -> compare -> project suggestions", async ({
    page,
  }) => {
    test.skip(!API_TOKEN, "RESEARCHBRIDGE_E2E_TOKEN is required for live API E2E");

    // Seed browser config before navigation (keeps token masked/out of Settings screenshot)
    await page.addInitScript(
      ({ token, base }) => {
        localStorage.setItem("researchbridge.token", token);
        localStorage.setItem("researchbridge.baseUrl", base);
        localStorage.setItem("researchbridge.theme", "light");
      },
      { token: API_TOKEN, base: API_BASE },
    );

    // Recorded offline search fixture pointing to ingested SQLite papers
    await page.route("**/v1/papers/search*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          status: "ok",
          data: {
            query: "attention is all you need",
            results: [
              {
                paper_id: PAPER_TR_ID,
                title: "Attention Is All You Need",
                authors: ["Ashish Vaswani", "Noam Shazeer"],
                year: 2017,
                venue: "NeurIPS",
                abstract_snippet: "We propose a new simple network architecture, the Transformer.",
                link: "https://arxiv.org/abs/1706.03762",
                source: "arxiv",
                doi: "10.48550/arXiv.1706.03762",
                arxiv_id: "1706.03762",
              },
              {
                paper_id: PAPER_BERT_ID,
                title: "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
                authors: ["Jacob Devlin"],
                year: 2019,
                venue: "NAACL",
                abstract_snippet: "We introduce BERT, Bidirectional Encoder Representations from Transformers.",
                link: "https://arxiv.org/abs/1810.04805",
                source: "arxiv",
                doi: null,
                arxiv_id: "1810.04805",
              },
            ],
          },
          sources: [],
          warnings: [],
          error: null,
        }),
      });
    });

    // 1. Search -> Save
    await page.goto("/search");
    await page.fill("#search-query", "attention is all you need");
    await page.getByRole("button", { name: /^Search$/i }).click();
    await expect(page.getByRole("link", { name: "Attention Is All You Need" })).toBeVisible();

    const saveBtns = page.getByRole("button", { name: /Save to library/i });
    await saveBtns.first().click();
    await expect(page.getByRole("button", { name: /^Saved$/i })).toBeVisible();
    await saveBtns.first().click();

    // 2. Paper view -> Summary with evidence & Ask
    await page.getByRole("link", { name: "Attention Is All You Need" }).click();
    await expect(page.getByRole("heading", { name: "Attention Is All You Need" })).toBeVisible();
    await expect(page.getByRole("button", { name: /Evidence/i }).first()).toBeVisible({
      timeout: 15_000,
    });

    await page.getByRole("tab", { name: "Ask" }).click();
    await page.fill("#ask-question", "What BLEU score does the Transformer achieve?");
    await page.getByRole("button", { name: /Ask with evidence/i }).click();
    await expect(page.locator(".answer-card")).toBeVisible({ timeout: 15_000 });

    // 3. Compare
    await page.goto("/compare");
    await page.getByText("Pick from your library").click();
    const checkboxes = page.locator('input[type="checkbox"]');
    await checkboxes.nth(0).check();
    await checkboxes.nth(1).check();
    await page.getByRole("button", { name: /Run comparison/i }).click();
    await expect(page.locator("table.rb-table")).toBeVisible({ timeout: 20_000 });

    // 4. Project analysis & grounded suggestions
    await page.goto("/project");
    await page.getByRole("button", { name: /Analyse allowlisted files/i }).click();
    await expect(page.getByText(/File audit/i)).toBeVisible({ timeout: 15_000 });
    await page.getByLabel("Attention Is All You Need").check();
    await page.getByRole("button", { name: /Generate grounded suggestions/i }).click();
    await expect(page.getByText(/Expected benefit:/i).first()).toBeVisible({ timeout: 15_000 });
  });

  test("axe WCAG AA checks and screenshots across pages, widths, and themes", async ({
    page,
  }) => {
    test.skip(!API_TOKEN, "RESEARCHBRIDGE_E2E_TOKEN is required");

    // Mask token in settings screenshot by using a placeholder or not revealing password input
    await page.addInitScript(
      ({ token, base }) => {
        localStorage.setItem("researchbridge.token", token);
        localStorage.setItem("researchbridge.baseUrl", base);
        localStorage.setItem("researchbridge.reducedMotion", "true");
      },
      { token: API_TOKEN, base: API_BASE },
    );

    const routes = [
      { name: "landing", path: "/" },
      { name: "search", path: "/search" },
      { name: "paper", path: `/papers/${PAPER_TR_ID}` },
      { name: "compare", path: "/compare" },
      { name: "project", path: "/project" },
      { name: "research-gaps", path: "/research-gaps" },
      { name: "library", path: "/library" },
      { name: "connect", path: "/connect" },
      { name: "settings", path: "/settings" },
    ];

    const widths = [
      { label: "1440", width: 1440, height: 900 },
      { label: "1024", width: 1024, height: 900 },
      { label: "390", width: 390, height: 844 },
    ];

    if (SHOT_DIR) {
      fs.mkdirSync(SHOT_DIR, { recursive: true });
    }

    for (const theme of ["light", "dark"] as const) {
      await page.addInitScript((t) => {
        localStorage.setItem("researchbridge.theme", t);
      }, theme);

      for (const route of routes) {
        await page.setViewportSize({ width: 1440, height: 900 });
        await page.goto(route.path, { waitUntil: "networkidle" });
        await page.waitForTimeout(250);

        const axeResults = await new AxeBuilder({ page })
          .withTags(["wcag2a", "wcag2aa"])
          .analyze();
        expect(
          axeResults.violations,
          `Axe violations on ${route.path} (${theme}): ${JSON.stringify(axeResults.violations, null, 2)}`,
        ).toEqual([]);

        if (SHOT_DIR) {
          for (const vp of widths) {
            await page.setViewportSize({ width: vp.width, height: vp.height });
            await page.waitForTimeout(100);
            await page.screenshot({
              path: path.join(SHOT_DIR, `${route.name}-${theme}-${vp.label}.png`),
              fullPage: true,
            });
          }
        }
      }
    }
  });
});
