import { chromium } from "../web/node_modules/playwright-core/index.mjs";

const chromePath =
  process.env.CHROME_PATH ??
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const url = process.env.FINCITE_URL ?? "http://127.0.0.1:8000/";
const output =
  process.env.FINCITE_SCREENSHOT ?? "tmp/fincite-settings-required.png";

const browser = await chromium.launch({
  executablePath: chromePath,
  headless: true,
});
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
await page.goto(url, { waitUntil: "networkidle" });
await page.locator("textarea").fill("2024年年报如何描述研发投入的变化？");
await page.locator(".composer button[type=submit]").click();
await page.waitForSelector(".settings-dialog", { state: "visible", timeout: 30_000 });
await page.screenshot({ path: output, fullPage: false });
console.log(`wrote ${output}`);
await browser.close();
