import { chromium } from "../web/node_modules/playwright-core/index.mjs";

const chromePath =
  process.env.CHROME_PATH ??
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const baseUrl = process.env.FINCITE_BASE_URL ?? "http://127.0.0.1:8000";
const output = process.env.FINCITE_SCREENSHOT ?? "tmp/fincite-history.png";

const browser = await chromium.launch({
  executablePath: chromePath,
  headless: true,
});
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
await page.goto(baseUrl, { waitUntil: "networkidle" });

const conversation = await page.evaluate(async (url) => {
  const response = await fetch(`${url}/api/v1/conversations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "历史记录验证" }),
  });
  return response.json();
}, baseUrl);

for (const question of ["2025年营业收入是多少", "那净利润呢？"]) {
  const response = await page.evaluate(
    async ({ url, conversationId, questionText }) =>
      fetch(`${url}/api/v1/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: questionText,
          conversation_id: conversationId,
        }),
      }).then((item) => item.json()),
    { url: baseUrl, conversationId: conversation.id, questionText: question },
  );
  if (response.status === "error") {
    throw new Error(`ask failed: ${JSON.stringify(response)}`);
  }
}

await page.reload({ waitUntil: "networkidle" });
const historyEntry = page.locator(".history-item button").first();
await historyEntry.waitFor({ state: "visible" });
await historyEntry.click();
await page.waitForFunction(
  () => document.querySelectorAll(".conversation-round").length >= 2,
  { timeout: 10_000 },
);
await page.screenshot({ path: output, fullPage: true });
console.log(`wrote ${output}`);
await browser.close();
