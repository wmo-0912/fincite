import { chromium } from "../web/node_modules/playwright-core/index.mjs";

const chromePath =
  process.env.CHROME_PATH ??
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const url =
  process.env.FINCITE_URL ??
  "http://127.0.0.1:8000/?q=2025%E5%B9%B4%E8%90%A5%E4%B8%9A%E6%94%B6%E5%85%A5%E6%98%AF%E5%A4%9A%E5%B0%91";
const output = process.env.FINCITE_SCREENSHOT ?? "tmp/fincite-pdfjs.png";

const browser = await chromium.launch({
  executablePath: chromePath,
  headless: true,
});
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
await page.goto(url, { waitUntil: "networkidle" });
await page.waitForFunction(
  () => {
    const status = document.querySelector(".pdf-status")?.textContent ?? "";
    const canvas = document.querySelector(".pdf-page-canvas");
    return (
      canvas instanceof HTMLCanvasElement &&
      canvas.width > 0 &&
      (status.includes("已高亮") || status.includes("未找到") || status.includes("无法"))
    );
  },
  { timeout: 30_000 },
);
await page.screenshot({ path: output, fullPage: false });
console.log(`wrote ${output}`);
await browser.close();
