"use strict";

const title = document.getElementById("title");
const content = document.getElementById("content");
const status = document.getElementById("status");
const publish = document.getElementById("publish");
const preview = document.getElementById("preview-area");
const save = document.getElementById("save");

let revision = null;
let activeDraftId = 1;
let saved = null;
let busy = false;

const history = document.createElement("section");
history.id = "revision-history";
document.querySelector("main").appendChild(history);

async function request(path, options = {}) {
    const response = await fetch(path, options);
    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.error || "Request failed");
    }

    return data;
}

function invalidate() {
    saved = null;
    publish.disabled = true;
    preview.hidden = true;
    status.textContent = "Unsaved private draft";
    if (typeof reviewPanel !== "undefined") {
        reviewPanel.replaceChildren();
    }
}

function applyDraft(draft) {
    activeDraftId = draft.id;
    title.value = draft.title;
    content.value = draft.content;
    revision = draft.revision;

    saved = {
        title: draft.title,
        content: draft.content
    };

    status.textContent =
        "Private draft · Saved revision " + revision;

    publish.disabled = true;
}

async function loadHistory() {
    const revisions = await request("/api/revisions?id=" + activeDraftId);

    const heading = document.createElement("h2");
    heading.textContent = "Revision History";

    history.replaceChildren(heading);

    for (const item of revisions) {
        const row = document.createElement("div");
        row.className = "revision-row";

        const name = document.createElement("strong");
        name.textContent = "Revision " + item.revision;

        const date = document.createElement("small");
        date.textContent = item.created_at + " UTC";

        const button = document.createElement("button");
        button.textContent = "View revision";

        button.addEventListener("click", () => {
            showPreview(item.title, item.content);
        });

        const restore = document.createElement("button");
        restore.textContent = "Restore revision";

        restore.addEventListener("click", () => {
            if (busy || revision === null) return;

            if (!window.confirm(
                "Load revision " + item.revision +
                " into the editor? Unsaved changes will be replaced."
            )) return;

            title.value = item.title;
            content.value = item.content;
            invalidate();

            status.textContent =
                "Revision " + item.revision +
                " restored into editor. Save Draft to preserve it.";

            title.focus();
        });

        row.append(name, date, button, restore);
        history.appendChild(row);
    }
}

function showPreview(articleTitle, articleContent) {
    const heading = document.createElement("h1");
    heading.textContent = articleTitle;

    const body = renderMarkdown(articleContent);

    preview.replaceChildren(heading, body);
    preview.hidden = false;
}

title.addEventListener("input", invalidate);
content.addEventListener("input", invalidate);

save.addEventListener("click", async () => {
    if (busy || revision === null) return;

    if (!title.value.trim() || !content.value.trim()) {
        status.textContent = "Title and content are required";
        return;
    }

    busy = true;
    save.disabled = true;
    publish.disabled = true;
    title.disabled = true;
    content.disabled = true;

    try {
        const draft = await request("/api/draft", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                id: activeDraftId,
                title: title.value,
                content: content.value,
                revision: revision
            })
        });

        applyDraft(draft);

        try {
            await loadHistory();
            await refreshArticleList();
        } catch {
            status.textContent += " · History refresh failed";
        }

    } catch (error) {
        status.textContent = error.message;

    } finally {
        busy = false;
        save.disabled = false;
        title.disabled = false;
        content.disabled = false;
    }
});

document.getElementById("preview").addEventListener("click", () => {
    if (!preview.hidden) {
        preview.hidden = true;
        return;
    }

    showPreview(title.value, content.value);
});

publish.addEventListener("click", () => {
    if (
        busy || !saved ||
        saved.title !== title.value ||
        saved.content !== content.value
    ) return;

    if (window.confirm(
        "Simulate publication of revision " + revision +
        "? Nothing will be published online."
    )) {
        status.textContent =
            "Publication simulated for revision " + revision;
        publish.disabled = true;
    }
});

async function initialize() {
    save.disabled = true;
    publish.disabled = true;
    title.disabled = true;
    content.disabled = true;

    try {
        applyDraft(await request("/api/draft"));
        await loadHistory();

        save.disabled = false;
        title.disabled = false;
        content.disabled = false;

    } catch {
        publish.disabled = true;
        status.textContent = "Unable to load private draft";
    }
}

initialize();

// Markdown formatting controls.
const toolbar = document.createElement("div");
toolbar.className = "editor-toolbar";
toolbar.setAttribute("role", "toolbar");
toolbar.setAttribute("aria-label", "Article formatting");

function formatSelection(before, after, placeholder) {
    if (content.disabled || busy) return;

    const start = content.selectionStart;
    const end = content.selectionEnd;
    const selected = content.value.slice(start, end);
    const value = selected || placeholder;

    content.setRangeText(
        before + value + after,
        start,
        end,
        "end"
    );

    content.focus();
    invalidate();
}

const tools = [
    ["H1", "\n# ", "\n", "Heading"],
    ["H2", "\n## ", "\n", "Subheading"],
    ["H3", "\n### ", "\n", "Section"],
    ["Bold", "**", "**", "Bold text"],
    ["Italic", "*", "*", "Italic text"],
    ["Bullet list", "\n- ", "\n", "List item"],
    ["Numbered list", "\n1. ", "\n", "List item"],
    ["Quote", "\n> ", "\n", "Quotation"],
    ["Inline code", "`", "`", "command"],
    ["Code block", "\n```\n", "\n```\n", "code"],
    ["Table", "\n", "\n",
        "| Feature | Description |\n" +
        "| --- | --- |\n" +
        "| Example | Details |"],
    ["Divider", "\n", "\n", "---"]
];

for (const [label, before, after, placeholder] of tools) {
    const button = document.createElement("button");

    button.type = "button";
    button.textContent = label;

    button.addEventListener("click", () => {
        formatSelection(before, after, placeholder);
    });

    toolbar.appendChild(button);
}

content.before(toolbar);

// Editorial Studio navigation.
const main = document.querySelector("main");
const editorSection = main.querySelector("section");
const metrics = main.querySelector(".metrics");

const navigation = [
    "Dashboard",
    "Source Library",
    "Draft Articles",
    "Review Queue",
    "Published Articles",
    "Media Library",
    "Revision History",
    "Website Settings",
    "Activity Logs"
];

const sidebar = document.querySelector("aside");
const navTitle = document.createElement("h3");
navTitle.textContent = "Editorial Studio";
sidebar.replaceChildren(navTitle);

const pagePanel = document.createElement("section");
pagePanel.id = "page-panel";
main.appendChild(pagePanel);

const descriptions = {
    "Source Library":
        "Google Drive source integration is pending.",
    "Review Queue":
        "No AI-generated articles awaiting review.",
    "Published Articles":
        "Production publishing is disabled in this prototype.",
    "Media Library":
        "Media ingestion and management are not connected.",
    "Website Settings":
        "Website configuration editing is pending.",
    "Activity Logs":
        "Persistent activity logging is pending."
};

function addText(parent, tag, value) {
    const element = document.createElement(tag);
    element.textContent = value;
    parent.appendChild(element);
    return element;
}

async function navigate(page) {
    for (const button of sidebar.querySelectorAll("button")) {
        const active = button.textContent === page;
        button.classList.toggle("active", active);

        if (active) {
            button.setAttribute("aria-current", "page");
        } else {
            button.removeAttribute("aria-current");
        }
    }

    main.querySelector("h1").textContent = page;

    metrics.hidden = page !== "Dashboard";
    editorSection.hidden = page !== "Draft Articles";
    history.hidden = page !== "Revision History";

    pagePanel.hidden = [
        "Draft Articles",
        "Revision History"
    ].includes(page);

    pagePanel.replaceChildren();

    if (page === "Dashboard") {
        addText(pagePanel, "h2", "Editorial overview");

        try {
            const draft = await request("/api/draft");
            addText(pagePanel, "p", "Latest saved article");
            addText(pagePanel, "h3", draft.title);
            addText(pagePanel, "p",
                "Saved revision: " + draft.revision);
        } catch {
            addText(pagePanel, "p", "Unable to load draft.");
        }

    } else if (page === "Revision History") {
        await loadHistory();

    } else if (page === "Review Queue") {
        await renderReviewQueue();

    } else if (page === "Website Settings") {
        await renderWebsiteSettings();

    } else if (page !== "Draft Articles") {
        addText(pagePanel, "h2", page);
        addText(pagePanel, "p", descriptions[page]);
    }
}

for (const page of navigation) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "nav-button";
    button.textContent = page;

    button.addEventListener("click", () => {
        navigate(page).catch(() => {
            pagePanel.hidden = false;
            pagePanel.textContent = "Unable to load section.";
        });
    });

    sidebar.appendChild(button);
}

navigate("Dashboard");

// Multiple article management.
const library = document.createElement("section");
library.id = "article-library";
editorSection.before(library);

const libraryHeading = document.createElement("h2");
libraryHeading.textContent = "Article Library";

const searchInput = document.createElement("input");
searchInput.placeholder = "Search private articles...";
searchInput.setAttribute("aria-label", "Search articles");

const newArticle = document.createElement("button");
newArticle.textContent = "+ New Article";

const articleList = document.createElement("div");
articleList.className = "article-list";

library.append(
    libraryHeading,
    newArticle,
    searchInput,
    articleList
);

let articles = [];

function canSwitchArticle() {
    if (busy || revision === null) return false;

    if (!saved ||
        saved.title !== title.value ||
        saved.content !== content.value) {
        return window.confirm(
            "Discard unsaved changes to the current article?"
        );
    }

    return true;
}

function renderArticleList() {
    const query = searchInput.value.trim().toLowerCase();

    articleList.replaceChildren();

    const matches = articles.filter(item =>
        item.title.toLowerCase().includes(query)
    );

    if (!matches.length) {
        addText(articleList, "p", "No matching articles.");
    }

    for (const item of matches) {
        const row = document.createElement("div");
        row.className = "article-item";

        const details = document.createElement("div");

        addText(details, "strong", item.title);
        addText(details, "small",
            "Private draft · Revision " + item.revision);

        const open = document.createElement("button");

        open.textContent =
            item.id === activeDraftId ? "Selected" : "Open";

        open.disabled = item.id === activeDraftId;

        open.addEventListener("click", async () => {
            if (!canSwitchArticle()) return;

            await switchArticle(item.id);
        });

        row.append(details, open);
        articleList.appendChild(row);
    }
}

async function refreshArticleList() {
    articles = await request("/api/drafts");

    renderArticleList();

    const count = metrics.querySelector("strong");

    if (count) {
        count.textContent = articles.length;
    }
}

function lockEditor(locked) {
    busy = locked;
    title.disabled = locked;
    content.disabled = locked;
    save.disabled = locked;
    newArticle.disabled = locked;
    publish.disabled = true;
}

async function switchArticle(id) {
    lockEditor(true);

    try {
        const draft = await request("/api/draft?id=" + id);

        applyDraft(draft);
        preview.hidden = true;
        history.replaceChildren();

        await loadHistory();
        await refreshArticleList();

    } catch {
        status.textContent = "Unable to load article";

    } finally {
        lockEditor(false);
    }
}

searchInput.addEventListener("input", renderArticleList);

newArticle.addEventListener("click", async () => {
    if (!canSwitchArticle()) return;

    const articleTitle = window.prompt(
        "Enter the new synthetic article title:"
    );

    if (!articleTitle || !articleTitle.trim()) return;

    lockEditor(true);

    try {
        const draft = await request("/api/drafts", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                title: articleTitle.trim(),
                content: "Synthetic article draft. Begin editing here."
            })
        });

        applyDraft(draft);
        preview.hidden = true;
        history.replaceChildren();

        await loadHistory();
        await refreshArticleList();

        title.focus();

    } catch (error) {
        status.textContent = error.message;

    } finally {
        lockEditor(false);
    }
});

// Display the library only on the Draft Articles page.
const navObserver = new MutationObserver(() => {
    library.hidden = editorSection.hidden;
});

navObserver.observe(editorSection, {
    attributes: true,
    attributeFilter: ["hidden"]
});

library.hidden = editorSection.hidden;

refreshArticleList().catch(() => {
    addText(articleList, "p", "Unable to load article library.");
});

window.addEventListener("beforeunload", event => {
    if (revision !== null && !saved) {
        event.preventDefault();
        event.returnValue = "";
    }
});

// Safe Markdown preview using DOM elements.
function renderMarkdown(markdown) {
    const root = document.createElement("div");
    root.className = "rendered-article";

    const lines = markdown.split(/\r?\n/);

    function inline(parent, value) {
        const pattern = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g;
        let cursor = 0;

        for (const match of value.matchAll(pattern)) {
            parent.append(
                document.createTextNode(
                    value.slice(cursor, match.index)
                )
            );

            const token = match[0];
            let element;

            if (token.startsWith("**")) {
                element = document.createElement("strong");
                element.textContent = token.slice(2, -2);
            } else if (token.startsWith("*")) {
                element = document.createElement("em");
                element.textContent = token.slice(1, -1);
            } else {
                element = document.createElement("code");
                element.textContent = token.slice(1, -1);
            }

            parent.appendChild(element);
            cursor = match.index + token.length;
        }

        parent.append(
            document.createTextNode(value.slice(cursor))
        );
    }

    let i = 0;

    while (i < lines.length) {
        const line = lines[i];

        if (!line.trim()) {
            i++;
            continue;
        }

        if (line.startsWith("```")) {
            const pre = document.createElement("pre");
            const code = document.createElement("code");
            const buffer = [];

            i++;

            while (i < lines.length &&
                   !lines[i].startsWith("```")) {
                buffer.push(lines[i++]);
            }

            if (i < lines.length) i++;

            code.textContent = buffer.join("\n");
            pre.appendChild(code);
            root.appendChild(pre);
            continue;
        }

        const heading = line.match(/^(#{1,6})\s+(.+)$/);

        if (heading) {
            const level = Math.min(6, heading[1].length + 1);
            const element = document.createElement("h" + level);

            inline(element, heading[2]);
            root.appendChild(element);
            i++;
            continue;
        }

        if (/^\s*---+\s*$/.test(line)) {
            root.appendChild(document.createElement("hr"));
            i++;
            continue;
        }

        if (line.startsWith("|") &&
            i + 1 < lines.length &&
            /^\|[\s:|-]+\|$/.test(lines[i + 1]) &&
            lines[i + 1].includes("---")) {

            const table = document.createElement("table");

            function addRow(value, container, tag) {
                const row = document.createElement("tr");

                for (const cell of value.split("|").slice(1, -1)) {
                    const element = document.createElement(tag);
                    inline(element, cell.trim());
                    row.appendChild(element);
                }

                container.appendChild(row);
            }

            const head = document.createElement("thead");
            addRow(line, head, "th");
            table.appendChild(head);

            const body = document.createElement("tbody");

            i += 2;

            while (i < lines.length &&
                   lines[i].startsWith("|")) {
                addRow(lines[i++], body, "td");
            }

            table.appendChild(body);
            root.appendChild(table);
            continue;
        }

        const unordered = /^[-*]\s+/;
        const ordered = /^\d+\.\s+/;

        if (unordered.test(line) || ordered.test(line)) {
            const numbered = ordered.test(line);
            const pattern = numbered ? ordered : unordered;
            const list = document.createElement(
                numbered ? "ol" : "ul"
            );

            while (i < lines.length && pattern.test(lines[i])) {
                const item = document.createElement("li");

                inline(item, lines[i].replace(pattern, ""));
                list.appendChild(item);
                i++;
            }

            root.appendChild(list);
            continue;
        }

        if (line.startsWith("> ")) {
            const quote = document.createElement("blockquote");
            inline(quote, line.slice(2));
            root.appendChild(quote);
            i++;
            continue;
        }

        const paragraph = document.createElement("p");
        inline(paragraph, line);
        root.appendChild(paragraph);
        i++;
    }

    return root;
}

// Persistent editorial review controls.
const reviewPanel = document.createElement("div");
reviewPanel.className = "review-panel";
document.querySelector(".actions").after(reviewPanel);

let reviewRequest = 0;

async function refreshReview() {
    const sequence = ++reviewRequest;
    const id = activeDraftId;
    const version = revision;

    publish.disabled = true;
    reviewPanel.replaceChildren();

    if (!saved || revision === null) return;

    const record = await request("/api/review?id=" + id);

    if (sequence !== reviewRequest ||
        id !== activeDraftId ||
        version !== revision ||
        !saved ||
        record.revision !== revision) return;

    addText(reviewPanel, "h3", "Editorial Review");

    const labels = {
        draft: "Private draft",
        review: "Awaiting review",
        approved: "Approved revision"
    };

    addText(reviewPanel, "p",
        labels[record.state] + " · Revision " + revision);

    function actionButton(label, action) {
        const button = document.createElement("button");
        button.textContent = label;

        button.addEventListener("click", async () => {
            if (busy || !saved ||
                id !== activeDraftId ||
                version !== revision) return;

            if (action === "approve" &&
                !window.confirm(
                    "Approve this exact saved revision?"
                )) return;

            lockEditor(true);
            button.disabled = true;

            try {
                await request("/api/review", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        id: id,
                        revision: version,
                        action: action
                    })
                });

                status.textContent = "Review state updated";

            } catch (error) {
                status.textContent = error.message;

            } finally {
                lockEditor(false);
                await refreshReview().catch(() => {
                    publish.disabled = true;
                });
            }
        });

        reviewPanel.appendChild(button);
    }

    if (record.state === "draft") {
        actionButton("Submit for Review", "submit");

    } else if (record.state === "review") {
        actionButton("Approve Revision", "approve");
        actionButton("Return to Draft", "return");

    } else if (record.state === "approved") {
        actionButton("Withdraw Approval", "return");
        publish.disabled = busy;
    }
}

async function renderReviewQueue() {
    const queue = await request("/api/review-queue");

    if (main.querySelector("h1").textContent !== "Review Queue") {
        return;
    }

    pagePanel.replaceChildren();
    addText(pagePanel, "h2", "Articles awaiting publication");

    if (!queue.length) {
        addText(pagePanel, "p", "No articles in the review queue.");
    }

    for (const item of queue) {
        const row = document.createElement("div");
        row.className = "article-item";

        const details = document.createElement("div");

        addText(details, "strong", item.title);
        addText(details, "small",
            "Revision " + item.revision + " · " +
            (item.review_state === "approved"
                ? "Approved"
                : "Awaiting review"));

        const open = document.createElement("button");
        open.textContent = "Review Article";

        open.addEventListener("click", async () => {
            if (!canSwitchArticle()) return;

            await switchArticle(item.id);
            await navigate("Draft Articles");
            await refreshReview();
        });

        row.append(details, open);
        pagePanel.appendChild(row);
    }
}

// Refresh review controls when the saved article changes.
const reviewObserver = new MutationObserver(() => {
    if (!busy && saved) {
        refreshReview().catch(() => {
            publish.disabled = true;
        });
    }
});

reviewObserver.observe(status, {
    childList: true,
    characterData: true,
    subtree: true
});

const reviewNavigationObserver = new MutationObserver(() => {
    if (!editorSection.hidden && saved && !busy) {
        refreshReview().catch(() => {
            publish.disabled = true;
        });
    }
});

reviewNavigationObserver.observe(editorSection, {
    attributes: true,
    attributeFilter: ["hidden"]
});

// Private website configuration editor.
let settingsDraft = null;
let settingsDirty = false;
let settingsBusy = false;

async function renderWebsiteSettings() {
    const record = await request("/api/settings");

    if (main.querySelector("h1").textContent !==
        "Website Settings") return;

    if (!settingsDirty) {
        settingsDraft = record;
    }

    const fields = {
        site_name: "Website Name",
        tagline: "Website Tagline",
        homepage_heading: "Homepage Heading",
        about_subtitle: "About Page Subtitle",
        footer_identity: "Footer Identity"
    };

    pagePanel.replaceChildren();

    addText(pagePanel, "h2", "Website Identity");

    const notice = addText(
        pagePanel,
        "p",
        "Private configuration · Revision " +
        settingsDraft.revision
    );

    const inputs = {};
    const form = document.createElement("div");
    form.className = "settings-form";

    for (const [key, label] of Object.entries(fields)) {
        const caption = document.createElement("label");
        caption.textContent = label;
        caption.htmlFor = "setting-" + key;

        const input = document.createElement("input");
        input.id = "setting-" + key;
        input.value = settingsDraft.configuration[key];

        inputs[key] = input;
        form.append(caption, input);
    }

    const saveSettings = document.createElement("button");
    saveSettings.textContent = "Save Settings";

    const resetSettings = document.createElement("button");
    resetSettings.textContent = "Discard Changes";

    const actions = document.createElement("div");
    actions.className = "actions";
    actions.append(saveSettings, resetSettings);

    const previewBox = document.createElement("div");
    previewBox.className = "website-preview";

    function updatePreview() {
        previewBox.replaceChildren();

        const banner = document.createElement("div");
        banner.className = "website-preview-banner";

        addText(banner, "h2", inputs.site_name.value);
        addText(banner, "p", inputs.tagline.value);

        const hero = document.createElement("div");
        hero.className = "website-preview-hero";

        addText(hero, "h2", inputs.homepage_heading.value);
        addText(hero, "h3", "About");
        addText(hero, "p", inputs.about_subtitle.value);

        const footer = document.createElement("div");
        footer.className = "website-preview-footer";

        addText(footer, "p", inputs.footer_identity.value);

        previewBox.append(banner, hero, footer);
    }

    for (const [key, input] of Object.entries(inputs)) {
        input.addEventListener("input", () => {
            settingsDirty = true;
            settingsDraft.configuration[key] = input.value;
            notice.textContent = "Unsaved configuration changes";
            updatePreview();
        });
    }

    saveSettings.addEventListener("click", async () => {
        if (settingsBusy) return;

        settingsBusy = true;
        saveSettings.disabled = true;
        resetSettings.disabled = true;

        for (const input of Object.values(inputs)) {
            input.disabled = true;
        }

        try {
            const configuration = {};

            for (const [key, input] of Object.entries(inputs)) {
                configuration[key] = input.value;
            }

            settingsDraft = await request("/api/settings", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    configuration: configuration,
                    revision: settingsDraft.revision
                })
            });

            settingsDirty = false;
            await renderWebsiteSettings();

        } catch (error) {
            notice.textContent = error.message;

        } finally {
            settingsBusy = false;
            saveSettings.disabled = false;
            resetSettings.disabled = false;

            for (const input of Object.values(inputs)) {
                input.disabled = false;
            }
        }
    });

    resetSettings.addEventListener("click", async () => {
        if (settingsBusy) return;

        if (!window.confirm(
            "Discard unsaved configuration changes?"
        )) return;

        settingsDirty = false;

        await renderWebsiteSettings().catch(() => {
            notice.textContent = "Unable to reload settings";
        });
    });

    pagePanel.append(form, actions);

    addText(pagePanel, "h2", "Website Preview");
    pagePanel.appendChild(previewBox);

    updatePreview();

    addText(pagePanel, "h2", "Configuration History");

    const versions = await request("/api/settings-history");

    if (main.querySelector("h1").textContent !==
        "Website Settings" || !pagePanel.contains(form)) return;

    for (const version of versions) {
        const row = document.createElement("div");
        row.className = "revision-row";

        addText(row, "strong", "Revision " + version.revision);
        addText(row, "small", version.created_at + " UTC");

        const restore = document.createElement("button");
        restore.textContent = "Restore Settings";

        restore.addEventListener("click", () => {
            if (settingsBusy) return;

            if (!window.confirm(
                "Load this historical configuration?"
            )) return;

            for (const key of Object.keys(inputs)) {
                inputs[key].value =
                    version.configuration[key];

                settingsDraft.configuration[key] =
                    version.configuration[key];
            }

            settingsDirty = true;

            notice.textContent =
                "Historical configuration loaded. Save to create a new revision.";

            updatePreview();
        });

        row.appendChild(restore);
        pagePanel.appendChild(row);
    }
}

window.addEventListener("beforeunload", event => {
    if (settingsDirty) {
        event.preventDefault();
        event.returnValue = "";
    }
});
