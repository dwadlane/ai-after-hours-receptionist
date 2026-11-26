// Plays a sample call in the built demo (dist/) and saves screenshots to docs/screenshots.
// Needs: npm install --ignore-scripts && npx playwright install chromium && npm run build
import { chromium } from "playwright";
import { pathToFileURL, fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const url = pathToFileURL(path.join(root, "dist", "index.html")).href;
const out = (n) => path.join(root, "docs", "screenshots", n);

const browser = await chromium.launch();
const sizes = [
  ["desktop", { width: 1366, height: 900 }, 1],
  ["mobile", { width: 390, height: 844 }, 2],
];
for (const [label, viewport, scale] of sizes) {
  for (const scheme of ["light", "dark"]) {
    const ctx = await browser.newContext({ viewport, deviceScaleFactor: scale, colorScheme: scheme, reducedMotion: "reduce", isMobile: label === "mobile" });
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => m.type() === "error" && !/fonts\.g/.test(m.text()) && errors.push(m.text()));
    await page.goto(url);
    await page.screenshot({ path: out(`${label}-${scheme}-top.png`) });
    if (scheme === "light") {
      await page.click("#play");
      await page.waitForFunction(() => document.querySelector("#state").textContent !== "In progress", null, { timeout: 8000 });
      await page.locator("#demo").scrollIntoViewIfNeeded();
      await page.waitForTimeout(300);
      const atBottom = await page.evaluate(() => { const l = document.querySelector("#log"); return l.scrollHeight - l.scrollTop - l.clientHeight < 2; });
      console.log(label, "chat scrolled to latest message:", atBottom);
      await page.locator("#demo").screenshot({ path: out(`${label}-call.png`) });
      await page.screenshot({ path: out(`${label}-full.png`), fullPage: true });
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      console.log(label, "horizontal overflow px:", overflow);
    }
    if (errors.length) console.log(label, scheme, "console errors:", errors);
    await ctx.close();
  }
}
await browser.close();
console.log("screenshots saved");
