"use strict";

const assert = require("node:assert/strict");
const { chromium } = require("playwright");

async function check(previewUrl, browser, width, height) {
    const page = await browser.newPage({ viewport: { width, height } });
    const requests = [];
    const failures = [];
    page.on("request", (request) => requests.push(request.url()));
    page.on("pageerror", (error) => failures.push(error.message));
    try {
        const entry = await page.goto(previewUrl.href);
        assert.equal(entry.status(), 200);
        const headers = await entry.allHeaders();
        assert.match(headers["content-security-policy"], /form-action 'none'/);
        assert.match(headers["content-security-policy"], /connect-src 'none'/);
        assert.equal(headers["x-robots-tag"], "noindex, nofollow");
        await page.keyboard.press("Tab");
        assert.equal(await page.evaluate(() => document.activeElement.textContent), "Skip to content");

        const dimension = page.locator("#dimension");
        assert.deepEqual(await dimension.locator("option").evaluateAll((items) => items.map((item) => item.value)), [
            "", "D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08",
        ]);
        await dimension.selectOption("D08");
        assert.equal(await page.locator("#empty").isVisible(), true);
        assert.equal(await page.locator("#result-count").textContent(), "0 sample case studies.");

        await dimension.selectOption("D06");
        assert.equal(await page.locator("#empty").isVisible(), false);
        assert.equal(await page.locator(".case:visible").count(), 1);
        const sample = page.locator(".case:visible");
        await sample.getByText("Read case outline").focus();
        await page.keyboard.press("Enter");
        assert.equal(await sample.locator("details").getAttribute("open"), "");
        await sample.getByRole("link", { name: "Use this topic in the inquiry preview" }).click();
        assert.equal(await page.evaluate(() => document.activeElement.id), "work-title");
        assert.equal(await page.locator("#inquiry-dimension").inputValue(), "D06");
        assert.match(await page.locator("#context").textContent(), /Validating inventory updates/);
        const requestCountBeforeSeal = requests.length;
        await page.getByRole("button", { name: "Preview inquiry context" }).click();
        assert.match(await page.locator("#inquiry-status").textContent(), /Nothing was sent or saved/);
        assert.equal(requests.length, requestCountBeforeSeal);
        assert.equal(await page.locator("input, textarea").count(), 0);
        assert.deepEqual(await page.evaluate(() => [localStorage.length, sessionStorage.length, document.cookie]), [0, 0, ""]);

        await page.getByRole("button", { name: "Clear case" }).click();
        assert.equal(await page.locator("#context").isVisible(), false);
        assert.equal(await page.evaluate(() => document.activeElement.id), "inquiry-dimension");
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        assert.deepEqual(failures, []);
        assert.equal(requests.every((url) => new URL(url).origin === previewUrl.origin), true);
    } finally {
        await page.close();
    }
}

async function main() {
    const url = new URL(process.argv[2]);
    assert.equal(url.hostname, "127.0.0.1");
    const executablePath = process.env.CHROMIUM_PATH;
    const browser = await chromium.launch({ executablePath, args: ["--no-sandbox"] });
    try {
        for (const [width, height] of [[1440, 900], [390, 844], [320, 568], [667, 320]]) {
            await check(url, browser, width, height);
        }
        assert.equal((await fetch(new URL("/AGENTS.md", url))).status, 404);
        assert.equal((await fetch(new URL("/.git/config", url))).status, 404);
        assert.equal((await fetch(url, { method: "POST", body: "synthetic" })).status, 501);
        console.log("Portfolio, keyboard, responsive, inquiry, no-network, and server boundary checks passed.");
    } finally {
        await browser.close();
    }
}

main().catch((error) => {
    console.error(error);
    process.exitCode = 1;
});
