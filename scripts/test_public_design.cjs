"use strict";

const assert = require("node:assert/strict");
const {mkdirSync, readFileSync} = require("node:fs");
const {createHash} = require("node:crypto");
const {join} = require("node:path");
const {chromium} = require("playwright");

const [base, output, axe] = process.argv.slice(2);
assert.equal(new URL(base).hostname, "127.0.0.1");
assert.equal(createHash("sha256").update(readFileSync(axe)).digest("hex"),
    "880970c081707360e64f34cea25ff91892f5bc95675b0776925b9709dd8a68bb");
mkdirSync(output, {recursive: true});

const prohibited = /\b(?:octal|dimensions?|d0[1-8])\b/i;

async function checkBranding(page) {
    const publicCopy = await page.evaluate(() => {
        const content = document.body.cloneNode(true);
        content.querySelectorAll("script, style").forEach(element => element.remove());
        const fields = [...document.querySelectorAll("[title], [aria-label], [alt], meta[content]")]
            .flatMap(element => ["title", "aria-label", "alt", "content"].map(field => element.getAttribute(field)));
        const schema = [...document.querySelectorAll('script[type="application/ld+json"]')]
            .map(element => element.textContent.replace(/https?:\/\/[^"\s]+/g, ""));
        return [document.title, content.textContent, ...fields, ...schema].filter(Boolean)
            .map(copy => copy.replace(/https?:\/\/[^"\s]+/g, "")).join(" ");
    });
    assert.ok(!prohibited.test(publicCopy), `Old branding on ${page.url()}: ${publicCopy.match(prohibited)}`);
}

(async () => {
    const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"]});
    let scans = 0;
    let violations = 0;
    try {
        for (const [name, width, height] of [["desktop", 1440, 1024], ["tablet", 820, 1180], ["mobile", 390, 844]]) {
            const context = await browser.newContext({viewport: {width, height}, reducedMotion: "reduce",
                permissions: ["clipboard-read", "clipboard-write"]});
            const page = await context.newPage();
            const response = await page.goto(base);
            assert.ok(response.ok());
            console.log(name, await page.evaluate(() => {
                const nav = performance.getEntriesByType("navigation")[0];
                return {domContentLoadedMs: Math.round(nav.domContentLoadedEventEnd),
                    loadMs: Math.round(nav.loadEventEnd), resources: performance.getEntriesByType("resource").length,
                    transferredBytes: nav.transferSize + performance.getEntriesByType("resource")
                        .reduce((bytes, resource) => bytes + resource.transferSize, 0)};
            }));

            await page.getByRole("button", {name: "Reject optional"}).click();
            assert.equal(await page.getByRole("heading", {name: "Technology Beyond Theory", exact: true}).count(), 1);
            assert.equal(await page.getByRole("heading", {name: "Explore Technology"}).count(), 1);
            assert.equal(await page.locator(".dimension-tile .dimension-icon svg").count(), 8);
            assert.equal((await page.locator(".home-network .orbit-signal").evaluate(element => getComputedStyle(element).animationName)), "none");
            const nodes = page.locator(".orbit-node");
            assert.equal(await nodes.count(), 8);
            await page.getByRole("link", {name: "About Me", exact: true}).focus();
            await page.keyboard.press("Tab");
            assert.ok(await nodes.first().locator(".orbit-tooltip").isVisible());
            await page.keyboard.press("Enter");
            await page.waitForURL("**/dimensions/**");
            await page.goto(base);
            const dimensions = await nodes.evaluateAll(items => items.map(item => new URL(item.href).pathname));
            const trigger = page.getByRole("link", {name: "Open the Knowledge Network"});
            await trigger.click();
            const network = page.getByRole("dialog", {name: "Knowledge Network"});
            const close = network.getByRole("button", {name: "Close knowledge network"});
            assert.ok(await close.evaluate(element => element === document.activeElement));
            const networkLinks = network.getByRole("link");
            assert.deepEqual(await networkLinks.evaluateAll(links => links.map(link => new URL(link.href).pathname)), dimensions);
            assert.equal(await network.locator(".kn-node > svg").count(), 8);
            assert.ok((await networkLinks.allTextContents()).every(label => !/\d/.test(label)));
            assert.equal(await page.locator(".home-network .orbit-node > svg").count(), 8);
            await page.mouse.move(1, 1);
            await page.screenshot({path: join(output, name + "-knowledge-network.png")});
            await close.press("Escape");
            await network.waitFor({state: "hidden"});
            assert.ok(await trigger.evaluate(element => element === document.activeElement));
            for (const [route, label] of [["/", "Work with me"], ["/about/", "Contact Bibek"], ["/privacy/", "databybibek@gmail.com"]]) {
                await page.goto(base + route);
                const contactLink = page.getByRole("link", {name: label, exact: true});
                const existingUrl = page.url();
                await contactLink.click();
                const contact = page.getByRole("dialog", {name: "Contact Bibek"});
                await contact.waitFor();
                assert.equal(page.url(), existingUrl);
                assert.equal(await contact.getByRole("link", {name: "Send email"}).getAttribute("href"), "mailto:databybibek@gmail.com");
                assert.equal(await contact.getByRole("link", {name: "Open WhatsApp"}).getAttribute("href"), "https://wa.me/9779845333556");
                await contact.getByText("+977 9845333556", {exact: true}).waitFor();
                await contact.getByRole("button", {name: "Copy number"}).click();
                await contact.getByRole("status").getByText("Copied to clipboard.").waitFor();
                assert.equal(await page.evaluate(() => navigator.clipboard.readText()), "+977 9845333556");
                if (label === "Work with me") await page.screenshot({path: join(output, name + "-contact.png")});
                await page.keyboard.press("Escape");
                await contact.waitFor({state: "hidden"});
                assert.ok(await contactLink.evaluate(element => document.activeElement === element));
            }
            const library = await page.goto(base + "/blog/");
            assert.ok(library.ok());
            const article = new URL(await page.locator(".post-card h3 a").first().getAttribute("href"), base).pathname;
            await page.getByRole("searchbox", {name: "Search articles"}).fill("no-matching-fixture");
            assert.match(await page.locator("#library-count").innerText(), /No articles/);
            await page.getByRole("searchbox", {name: "Search articles"}).fill("");
            assert.ok(await page.locator(".post-card").first().isVisible());

            const routes = [["home", "/"], ["library", "/blog/"], ["article", article], ["learning", "/blog/#learning-paths"],
                ["portfolio", "/about/"], ["categories", "/categories/"], ["privacy", "/privacy/"], ["404", "/404.html"],
                ...dimensions.map((path, index) => ["dimension-" + (index + 1), path])];
            for (const [label, path] of routes) {
                assert.ok((await page.goto(base + path)).ok());
                await checkBranding(page);
                assert.equal(await page.locator("main h1").count(), 1);
                assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
                    `${name}: overflow on ${path}`);
                if (label === "categories") {
                    assert.equal(await page.locator("#taxonomy-heading + .platform-grid details").count(), 8);
                    await page.locator("summary").filter({hasText: /^Network Engineering$/}).click();
                    assert.ok(await page.getByRole("link", {name: "Networking Fundamentals", exact: true}).isVisible());
                }
                if (label === "article") {
                    assert.ok(await page.getByRole("navigation", {name: "On this page"}).isVisible());
                    const first = page.getByRole("navigation", {name: "On this page"}).getByRole("link").first();
                    await first.click();
                    assert.ok(new URL(page.url()).hash);
                    await page.evaluate(() => scrollTo(0, 0));
                }
                if (name === "desktop" || ["home", "library", "article", "dimension-4", "portfolio"].includes(label)) {
                    await page.addScriptTag({path: axe});
                    const results = await page.evaluate(() => axe.run({runOnly: {type: "tag",
                        values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]}}));
                    scans++;
                    violations += results.violations.length;
                    if (results.violations.length) console.log(name, label, results.violations.map(rule =>
                        [rule.id, rule.nodes.map(node => node.target)]));
                }
                await page.screenshot({path: join(output, name + "-" + label + ".png"),
                    fullPage: !["learning", "article"].includes(label)});
            }
            await page.goto(base);
            const toggle = page.getByRole("button", {name: "Light mode"});
            await toggle.click();
            assert.equal(await toggle.getAttribute("aria-pressed"), "true");
            await page.reload();
            assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
            for (const [label, route] of [["home", "/"], ["article", article], ["privacy", "/privacy/"]]) {
                await page.goto(base + route);
                await page.addScriptTag({path: axe});
                const results = await page.evaluate(() => axe.run({runOnly: {type: "tag",
                    values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]}}));
                scans++;
                violations += results.violations.length;
                if (results.violations.length) console.log(name, "light", label, results.violations.map(rule =>
                    [rule.id, rule.nodes.map(node => node.target)]));
                await page.screenshot({path: join(output, name + "-light-" + label + ".png")});
            }
            await context.close();
        }
        const expansion = process.env.DBB_EXPANSION_URL;
        if (expansion) {
            assert.equal(new URL(expansion).hostname, "127.0.0.1");
            const context = await browser.newContext({permissions: ["clipboard-read", "clipboard-write"]});
            const page = await context.newPage();
            await page.goto(expansion + "/categories/");
            await page.locator("summary").filter({hasText: /^Network Engineering$/}).click();
            const category = page.getByRole("link", {name: "Fixture Network Lab", exact: true}).first();
            assert.match(await category.getAttribute("href"), /network-engineering\/#fixture-network-lab$/);
            await category.click();
            await page.waitForURL("**/dimensions/network-engineering/#fixture-network-lab");
            assert.ok(await page.getByRole("heading", {name: "Fixture exercises"}).isVisible());
            assert.ok(await page.getByRole("heading", {name: "Fixture series"}).isVisible());
            await page.goto(expansion + "/blog/2026/01/01/fixture-network/");
            assert.ok(await page.getByRole("img", {name: "Synthetic cover"}).isVisible());
            await page.getByRole("button", {name: "Copy code"}).click();
            assert.equal((await page.evaluate(() => navigator.clipboard.readText())).trim(), 'print("fixture")');
            await context.close();
        }
        console.log({scans, violations});
        assert.equal(violations, 0);
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
