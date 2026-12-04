"use strict";

const assert = require("node:assert/strict");
const playwright = require("playwright");

const ownerSecret = "synthetic-preview-secret";
const token = "synthetic-csrf";
const inert = "<img src=x onerror=alert(1)>";
const baselineSettings = {
    site_name: "Data by Bibek", tagline: "Synthetic tagline",
    homepage_heading: "Technology Beyond Theory", about_subtitle: "Synthetic subtitle",
    footer_identity: "Synthetic footer"
};

async function verify(browser, url, viewport) {
    const context = await browser.newContext({ viewport });
    const page = await context.newPage();
    const errors = [];
    const privateCalls = [];
    const resourceRequests = [];
    let draft = { id: 1, title: "Synthetic draft", content: "Initial draft", revision: 1 };
    let settings = { revision: 1, configuration: { ...baselineSettings } };
    let review = { revision: 1, state: "draft" };
    let authenticated = false;
    let failReset = false;
    let failSave = false;
    let delaySettings = false;
    let delayedResponse;
    let originalSettings = settings;

    page.on("pageerror", error => errors.push(error.message));
    page.on("request", request => resourceRequests.push(request.url()));
    page.on("dialog", dialog => dialog.accept());
    await page.route("**/api/**", async route => {
        const req = route.request();
        const path = new URL(req.url()).pathname;
        const method = req.method();
        const respond = (body, status = 200) => route.fulfill({ json: body, status });
        if (path === "/api/session") return respond(authenticated ? { authenticated, csrf_token: token } : { authenticated });
        if (path === "/api/login") {
            assert.deepEqual(req.postDataJSON(), { owner_secret: ownerSecret });
            authenticated = true;
            return respond({ authenticated, csrf_token: token });
        }
        privateCalls.push([path, method]);
        if (!authenticated) return respond({ error: "Sign in required" }, 401);
        if (method === "POST") assert.equal(req.headers()["x-dbb-csrf"], token);
        if (path === "/api/logout") {
            authenticated = false;
            return respond({ authenticated });
        }
        if (path === "/api/draft") {
            if (method === "POST") {
                const changes = req.postDataJSON();
                assert.equal(changes.revision, draft.revision);
                draft = { ...draft, title: changes.title, content: changes.content, revision: draft.revision + 1 };
                review = { revision: draft.revision, state: "draft" };
            }
            return respond(draft);
        }
        if (path === "/api/drafts") return respond([draft]);
        if (path === "/api/revisions") return respond([{ ...draft, created_at: "2026-01-01" }]);
        if (path === "/api/review") {
            if (method === "POST") {
                const action = req.postDataJSON().action;
                review = { ...review, state: { submit: "review", approve: "approved", return: "draft" }[action] };
            }
            return respond(review);
        }
        if (path === "/api/review-queue") return respond([]);
        if (path === "/api/settings-history") return respond([{ ...originalSettings, created_at: "2026-01-01" }]);
        if (path === "/api/settings" && method === "POST") {
            assert.equal(req.postDataJSON().revision, settings.revision);
            if (failSave) return respond({ error: "Synthetic conflict" }, 409);
            settings = { revision: settings.revision + 1, configuration: req.postDataJSON().configuration };
            return respond(settings);
        }
        if (path === "/api/settings") {
            if (failReset) return respond({ error: "Synthetic failure" }, 503);
            if (delaySettings) {
                delayedResponse = () => respond(settings);
                return;
            }
            return respond(settings);
        }
        return respond({ error: "Unexpected test request" }, 404);
    });

    const nav = name => page.getByRole("button", { name, exact: true });
    const title = page.getByLabel("Article Title");
    const article = page.getByLabel("Article Content", { exact: true });
    const setting = page.getByLabel("Website Name");
    const preview = page.locator("#preview-area");
    try {
        await page.goto(url);
        await page.locator("#auth-status").getByText("Sign in to open the studio.").waitFor();
        assert.deepEqual(privateCalls, []);
        assert.equal(await page.locator(".workspace").isVisible(), false);
        await page.getByLabel("Owner access secret").fill(ownerSecret);
        await nav("Sign in").click();
        await nav("Draft Articles").click();
        await page.locator("#status").getByText("Saved revision 1").waitFor();

        const visualToggle = nav("Visual editing");
        const visual = page.getByRole("textbox", { name: "Visual article content" });
        await visualToggle.click();
        assert.equal(await visual.getByText("Initial draft").isVisible(), true);
        await visual.evaluate(element => {
            const selection = window.getSelection();
            selection.selectAllChildren(element.firstElementChild);
        });
        await page.locator("#visual-controls").getByRole("button", { name: "Bold" }).click();
        assert.equal(await article.inputValue(), "**Initial draft**");
        assert.equal(await visual.locator("b, strong").textContent(), "Initial draft");
        await visual.evaluate(element => {
            const selection = window.getSelection();
            selection.selectAllChildren(element.firstElementChild);
            const clipboardData = new DataTransfer();
            clipboardData.setData("text/html", '<img src=x onerror="window.compromised=true">');
            clipboardData.setData("text/plain", "<demo>");
            element.dispatchEvent(new ClipboardEvent("paste", { clipboardData, bubbles: true, cancelable: true }));
        });
        assert.equal(await visual.locator("img, demo").count(), 0);
        assert.match(await article.inputValue(), /\\<demo\\>/);
        await visualToggle.click();
        assert.equal(await article.isVisible(), true);
        const safeReference = "[Guide](https://example.invalid/guide)\n\n"
            + "![Sample equipment](/api/private-raster?id=" + "a".repeat(64) + ")";
        await article.fill(safeReference);
        await visualToggle.click();
        await visual.locator('[data-reference="link"]').waitFor();
        await visual.getByRole("img", {name:"Sample equipment"}).waitFor();
        assert.equal(await visual.locator("a").count(),0);
        assert.equal(await article.inputValue(), safeReference);
        await visual.locator('[data-reference="link"]').evaluate(link => {
            const range = document.createRange();
            range.selectNodeContents(link);
            const selection = window.getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
        });
        const linkAnswers = ["Updated guide", "/blog/guide/"];
        await page.evaluate(answers => { window.prompt = () => answers.shift(); }, linkAnswers);
        await nav("Add or edit link").click();
        assert.match(await article.inputValue(), /^\[Updated guide\]\(\/blog\/guide\/\)/);
        await visual.getByRole("img", {name:"Sample equipment"}).evaluate(image => {
            const range = document.createRange();
            range.selectNode(image);
            const selection = window.getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
        });
        const raster = "/api/private-raster?id=" + "b".repeat(64);
        await page.evaluate(answers => { window.prompt = () => answers.shift(); }, ["Revised sample", raster]);
        await nav("Add or edit private image").click();
        await visual.getByRole("img", {name:"Revised sample"}).waitFor();
        assert.ok((await article.inputValue()).endsWith("![Revised sample](" + raster + ")"));
        await visualToggle.click();

        const fenced = "```json\n{\n  \"enabled\": true\n}\n```\n";
        await article.fill(fenced);
        await visualToggle.click();
        await visual.locator("pre code").waitFor();
        assert.equal(await article.inputValue(), fenced);
        await visual.locator("pre code").evaluate(code => {
            code.textContent = code.textContent.replace("true", "false");
            code.dispatchEvent(new InputEvent("input", {bubbles:true}));
        });
        assert.equal(await article.inputValue(), fenced.replace("true", "false"));
        await visualToggle.click();
        const table = "| Key | Value |\n| :--- | ---: |\n| A | B |\n";
        await article.fill(table);
        await visualToggle.click();
        const cell = visual.getByRole("cell", {name:"B",exact:true});
        await cell.waitFor();
        await cell.evaluate(node => {
            const range = document.createRange();
            range.selectNodeContents(node);
            const selection = window.getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
        });
        await page.keyboard.insertText("Updated");
        assert.equal(await article.inputValue(), table.replace("| B |", "| Updated |"));
        await visualToggle.click();
        const unsupported = "| Key | Value |\n| --- | --- |\n| A |\n";
        await article.fill(unsupported);
        await visualToggle.click();
        assert.equal(await article.inputValue(), unsupported);
        assert.equal(await visual.isVisible(), false);
        await page.getByText("This draft contains Markdown outside", { exact: false }).waitFor();

        await title.fill(inert);
        await article.fill("alpha\nbeta\n");
        await article.evaluate(element => element.setSelectionRange(0, element.value.length));
        await page.getByRole("button", { name: "Numbered list" }).click();
        assert.equal(await article.inputValue(), "1. alpha\n2. beta\n");
        assert.equal(await article.evaluate(element => document.activeElement === element), true);
        await nav("Preview").click();
        assert.equal(await preview.locator("li").count(), 2);
        assert.equal(await preview.locator("h2").textContent(), inert);
        await article.fill("first\n```\nlast");
        await article.evaluate(element => element.setSelectionRange(0, element.value.length));
        await nav("Code block").click();
        assert.equal(await article.inputValue(), "````\nfirst\n```\nlast\n````");
        await page.waitForFunction(() =>
            document.querySelector("#preview-area pre")?.textContent === "first\n```\nlast"
        );
        await article.fill("**Bold** and *italic* and `literal`\n" + inert +
            "\n[unsafe](javascript:alert(1))\n![remote](https://example.invalid/image.png)\n");
        await preview.locator("strong").getByText("Bold", { exact: true }).waitFor();
        assert.equal(await preview.locator("em").textContent(), "italic");
        assert.equal(await preview.locator("code").textContent(), "literal");
        assert.equal(await preview.locator("img, a, script, iframe").count(), 0);
        assert.match(await preview.textContent(), /<img src=x onerror=alert\(1\)>/);

        await nav("Save Draft").click();
        await page.locator("#status").getByText("Saved revision 2").waitFor();
        await nav("Submit for Review").click();
        await nav("Approve Revision").click();
        await nav("Withdraw Approval").waitFor();
        assert.equal(await nav("Simulate Publish").isEnabled(), true);
        await nav("Simulate Publish").click();
        await page.locator("#status").getByText("Publication simulated").waitFor();
        await nav("Revision History").click();
        await nav("View revision").click();
        await preview.getByText("Saved revision 2", { exact: true }).waitFor();
        assert.equal(await preview.isVisible(), true);
        assert.equal(await preview.evaluate(element => document.activeElement === element), true);

        await nav("Website Settings").click();
        await setting.fill(inert);
        assert.equal(await page.locator(".website-preview img, .website-preview script").count(), 0);
        assert.equal(await page.locator(".website-preview-banner h2").textContent(), inert);
        await nav("Dashboard").click();
        await nav("Website Settings").click();
        assert.equal(await setting.inputValue(), inert);
        failReset = true;
        await nav("Discard Changes").click();
        await page.getByText("Unable to reload settings · Edits retained.").waitFor();
        assert.equal(await setting.inputValue(), inert);
        failReset = false;
        failSave = true;
        await nav("Save Settings").click();
        await page.getByText("Synthetic conflict · Edits retained.").waitFor();
        assert.equal(await setting.inputValue(), inert);
        failSave = false;
        await nav("Save Settings").click();
        await page.getByText("Private configuration · Revision 2").waitFor();
        assert.equal(await setting.inputValue(), inert);
        await nav("Restore Settings").click();
        assert.equal(await setting.inputValue(), baselineSettings.site_name);
        await nav("Save Settings").click();
        await page.getByText("Private configuration · Revision 3").waitFor();

        await nav("Dashboard").click();
        delaySettings = true;
        await nav("Website Settings").click();
        while (!delayedResponse) await new Promise(resolve => setTimeout(resolve, 10));
        await nav("Draft Articles").click();
        await delayedResponse();
        assert.equal(await page.locator("main > h1").textContent(), "Draft Articles");
        assert.equal(await setting.count(), 0);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);

        await nav("Sign out").click();
        await page.getByText("Signed out.", { exact: true }).waitFor();
        assert.equal(await title.inputValue(), "");
        assert.equal(await article.inputValue(), "");
        assert.equal(await preview.textContent(), "");
        assert.equal(await page.locator(".metrics strong").first().textContent(), "0");
        assert.equal(await page.locator(".workspace").isVisible(), false);
        assert.deepEqual(await page.evaluate(() => [localStorage.length, sessionStorage.length]), [0, 0]);

        await page.getByLabel("Owner access secret").fill(ownerSecret);
        await nav("Sign in").click();
        await nav("Draft Articles").click();
        await page.locator("#status").getByText("Saved revision 2").waitFor();
        authenticated = false;
        await nav("Review Queue").click();
        await page.getByText("The local session expired or was closed. Sign in to continue.").waitFor();
        assert.equal(await title.inputValue(), "");
        assert.equal(await article.inputValue(), "");
        assert.equal(await page.locator(".workspace").isVisible(), false);
        assert.equal(resourceRequests.every(requestUrl => new URL(requestUrl).origin === new URL(url).origin), true);
        assert.deepEqual(errors, []);
    } finally {
        await context.close();
    }
}

(async () => {
    const url = new URL(process.argv[2]);
    assert.equal(url.hostname, "127.0.0.1");
    const engine = process.env.DBB_BROWSER_ENGINE || "chromium";
    assert.ok(["chromium", "firefox", "webkit"].includes(engine));
    const options = engine === "chromium"
        ? { executablePath: process.env.CHROMIUM_PATH, args: ["--no-sandbox"] }
        : {};
    const browser = await playwright[engine].launch(options);
    try {
        for (const viewport of [{ width: 1440, height: 900 }, { width: 768, height: 1024 }, { width: 390, height: 844 }]) {
            await verify(browser, url.href, viewport);
        }
        console.log("Studio sign-in, inert preview, visual Markdown round-trip and paste, edit/review/history, settings, and sign-out passed at desktop, tablet and mobile sizes on " + engine + ".");
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exitCode = 1; });
