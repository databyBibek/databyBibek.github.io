"use strict";

const title = document.getElementById("title");
const content = document.getElementById("content");
const status = document.getElementById("status");
const publish = document.getElementById("publish");
const preview = document.getElementById("preview-area");
const previewButton = document.getElementById("preview");
const save = document.getElementById("save");
const workspace = document.querySelector(".workspace");
const signInPanel = document.getElementById("owner-sign-in");
const signIn = document.getElementById("sign-in");
const signOut = document.getElementById("sign-out");
const ownerSecret = document.getElementById("owner-secret");
const authStatus = document.getElementById("auth-status");

const visualModeButton = document.getElementById("visual-mode");
const restoreVisualButton = document.getElementById("restore-visual");
const visualStatus = document.getElementById("visual-mode-status");
const visualSource = document.getElementById("visual-source");
const visualContent = document.getElementById("visual-content");
const visualControls = document.getElementById("visual-controls");
const visualBlockFormat = document.getElementById("visual-block-format");
const markdownSource = content.parentElement;
let visualMode = false;
let visualSyncFailed = false;
let visualRange = null;
let visualEnvelope = { leading: "", trailing: "" };

let csrfToken = null;
let demoReleaseDraft = null;
let sessionEpoch = 0;


let revision = null;
let activeDraftId = 1;
let saved = null;
let busy = false;
let draftPreview = false;
let previewFrame = 0;
let historyRequest = 0;

const revisionHistory = document.createElement("section");
revisionHistory.id = "revision-history";
document.querySelector("main").appendChild(revisionHistory);

async function request(path, options = {}) {
    const epoch = sessionEpoch;
    const publicRequest = path === "/api/session" || path === "/api/login";
    if (!publicRequest && !csrfToken) throw new Error("Sign in required");
    const headers = new Headers(options.headers);
    if (options.method === "POST" && !publicRequest) {
        headers.set("X-DBB-CSRF", csrfToken);
    }
    const response = await fetch(path, { ...options, headers, cache: "no-store" });
    if (epoch !== sessionEpoch) throw new Error("Session changed");
    if (response.status === 401 && !publicRequest) {
        clearSession("The local session expired or was closed. Sign in to continue.");
        throw new Error("Session ended");
    }
    const data = await response.json();
    if (epoch !== sessionEpoch) throw new Error("Session changed");

    if (!response.ok) {
        throw new Error(data.error || "Request failed");
    }

    return data;
}

function invalidate() {
    saved = null;
    publish.disabled = true;
    if (draftPreview && !preview.hidden) {
        window.cancelAnimationFrame(previewFrame);
        previewFrame = window.requestAnimationFrame(() => showPreview(title.value, content.value));
    } else {
        hidePreview();
    }
    if (status.textContent !== "Unsaved private draft") {
        status.textContent = "Unsaved private draft";
    }
    if (typeof reviewPanel !== "undefined") {
        reviewPanel.replaceChildren();
    }
}

function applyDraft(draft) {
    const remainVisual = visualMode && activeDraftId === draft.id;
    exitVisualMode();
    activeDraftId = draft.id;
    title.value = draft.title;
    content.value = draft.content;
    revision = draft.revision;
    if (remainVisual) prepareVisualMode();

    saved = {
        title: draft.title,
        content: draft.content
    };

    status.textContent =
        "Private draft · Saved revision " + revision;

    publish.disabled = true;
}

async function loadHistory() {
    const sequence = ++historyRequest;
    const id = activeDraftId;
    const version = revision;
    const revisions = await request("/api/revisions?id=" + id);
    if (sequence !== historyRequest || id !== activeDraftId || version !== revision) return;

    const heading = document.createElement("h2");
    heading.textContent = "Revision History";

    revisionHistory.replaceChildren(heading);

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
            if (busy || id !== activeDraftId) return;
            navigate("Draft Articles").then(() => {
                draftPreview = false;
                showPreview(item.title, item.content, "Saved revision " + item.revision);
                preview.focus();
            });
        });

        const restore = document.createElement("button");
        restore.textContent = "Restore revision";

        restore.addEventListener("click", () => {
            if (busy || revision === null || id !== activeDraftId) return;

            if (!window.confirm(
                "Load revision " + item.revision +
                " into the editor? Unsaved changes will be replaced."
            )) return;

            exitVisualMode();
            title.value = item.title;
            content.value = item.content;
            hidePreview();
            invalidate();

            status.textContent =
                "Revision " + item.revision +
                " restored into editor. Save Draft to preserve it.";

            navigate("Draft Articles").then(() => title.focus());
        });

        const compare = addText(row, "button", "Compare with current");
        compare.type = "button";
        compare.disabled = item.revision === version;
        compare.addEventListener("click", () => {
            if (busy || id !== activeDraftId || version !== revision) return;
            const current = revisions.find(existing => existing.revision === version);
            if (!current) return;
            const entry = document.createElement("section");
            entry.id = "revision-comparison";
            entry.setAttribute("aria-labelledby", "revision-comparison-heading");
            entry.tabIndex = -1;
            const heading = addText(entry, "h3", "Saved revision comparison");
            heading.id = "revision-comparison-heading";
            const pair = document.createElement("div");
            pair.className = "revision-diff";
            for (const draft of [item, current]) {
                const side = document.createElement("div");
                addText(side, "h4", "Revision " + draft.revision + ": " + draft.title);
                addText(side, "pre", draft.content);
                pair.appendChild(side);
            }
            entry.appendChild(pair);
            revisionHistory.querySelector("#revision-comparison")?.remove();
            revisionHistory.appendChild(entry);
            entry.focus();
        });
        row.prepend(name, date, button, restore);
        revisionHistory.appendChild(row);
    }
}

function showPreview(articleTitle, articleContent, label = "Current draft preview") {
    const heading = document.createElement("h2");
    heading.textContent = articleTitle;
    const source = document.createElement("p");
    source.className = "editor-help";
    source.textContent = label;

    const body = renderMarkdown(articleContent);
    preview.replaceChildren(source, heading, body);
    preview.tabIndex = -1;
    preview.hidden = false;
    preview.parentElement.classList.add("has-preview");
    previewButton.setAttribute("aria-expanded", "true");
    previewButton.textContent = "Hide Preview";
}

function hidePreview() {
    window.cancelAnimationFrame(previewFrame);
    draftPreview = false;
    preview.hidden = true;
    preview.parentElement.classList.remove("has-preview");
    previewButton.setAttribute("aria-expanded", "false");
    previewButton.textContent = "Preview";
}

title.addEventListener("input", invalidate);
content.addEventListener("input", invalidate);

save.addEventListener("click", async () => {
    if (busy || revision === null || visualSyncFailed) return;

    if (!title.value.trim() || !content.value.trim()) {
        status.textContent = "Title and content are required";
        return;
    }

    lockEditor(true);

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
        if (csrfToken) {
            lockEditor(false);
            refreshReview().catch(() => { publish.disabled = true; });
        }
    }
});

previewButton.addEventListener("click", () => {
    if (!preview.hidden) {
        hidePreview();
        return;
    }

    draftPreview = true;
    showPreview(title.value, content.value);
});

publish.addEventListener("click", async () => {
    if (
        busy || !saved ||
        saved.title !== title.value ||
        saved.content !== content.value
    ) return;

    if (window.confirm(
        "Simulate publication of revision " + revision +
        " in this local studio?"
    )) {
        if (activeDraftId === demoReleaseDraft) {
            const id = activeDraftId;
            const version = revision;
            publish.disabled = true;
            try {
                await request("/api/demo-release", {
                    method: "POST", headers: {"Content-Type": "application/json"},
                    body: JSON.stringify({id, revision: version, confirmed: true})
                });
                if (activeDraftId === id && revision === version && csrfToken) {
                    status.textContent = "Synthetic release staged in the private preview.";
                }
            } catch (error) {
                if (activeDraftId === id && revision === version && csrfToken) {
                    status.textContent = error.message;
                    publish.disabled = false;
                }
            }
        } else {
            status.textContent = "Publication simulated locally for revision " + revision;
            publish.disabled = true;
        }
    }
});

async function initialize() {
    lockEditor(true);

    try {
        applyDraft(await request("/api/draft"));
        lockEditor(false);
        await refreshReview();

    } catch {
        publish.disabled = true;
        status.textContent = "Unable to load private draft";
    }
}

// Markdown formatting controls.
const toolbar = document.createElement("div");
toolbar.className = "editor-toolbar";
toolbar.setAttribute("role", "toolbar");
toolbar.setAttribute("aria-label", "Article formatting");

function formatInline(before, after, placeholder) {
    if (content.disabled || busy) return;
    const start = content.selectionStart;
    const end = content.selectionEnd;
    const value = content.value.slice(start, end) || placeholder;
    content.setRangeText(before + value + after, start, end, "end");
    content.focus();
    content.setSelectionRange(start + before.length, start + before.length + value.length);
    invalidate();
}

function formatLines(prefix, placeholder) {
    if (content.disabled || busy) return;
    const start = content.selectionStart === 0 ? 0 :
        content.value.lastIndexOf("\n", content.selectionStart - 1) + 1;
    // When the selection ends at the next line's start, leave that line alone.
    const searchFrom = Math.max(start, content.selectionEnd -
        Number(content.selectionEnd > start && content.value[content.selectionEnd - 1] === "\n"));
    const nextBreak = content.value.indexOf("\n", searchFrom);
    const end = nextBreak === -1 ? content.value.length : nextBreak;
    const selected = content.value.slice(start, end);
    let index = 0;
    const formatted = (selected || placeholder).split("\n").map(line =>
        line.trim() ? prefix(++index) + line : line
    ).join("\n");
    content.setRangeText(formatted, start, end, "end");
    content.focus();
    content.setSelectionRange(selected ? start : start + prefix(1).length, start + formatted.length);
    invalidate();
}

function insertBlock(before, after, placeholder) {
    if (content.disabled || busy) return;
    const start = content.selectionStart;
    const end = content.selectionEnd;
    const value = content.value.slice(start, end) || placeholder;
    const opening = (start && content.value[start - 1] !== "\n" ? "\n" : "") + before;
    const closing = after + (end < content.value.length && content.value[end] !== "\n" ? "\n" : "");
    content.setRangeText(opening + value + closing, start, end, "end");
    content.focus();
    content.setSelectionRange(start + opening.length, start + opening.length + value.length);
    invalidate();
}

function insertTemplate(template) {
    // Insert below the selected line and keep its source text intact.
    const end = content.selectionEnd;
    const lineBreak = content.value.indexOf("\n", end);
    const position = lineBreak === -1 ? content.value.length : lineBreak;
    content.setSelectionRange(position, position);
    insertBlock("", "", template);
}

function formatCodeBlock() {
    const selected = content.value.slice(content.selectionStart, content.selectionEnd);
    let length = 3;
    for (const [run] of selected.matchAll(/`+/g)) {
        if (run.length >= length) length = run.length + 1;
    }
    const fence = "`".repeat(length);
    insertBlock(fence + "\n", "\n" + fence, "code");
}

const tools = [
    ["H1", "Heading level 1", () => formatLines(() => "# ", "Heading")],
    ["H2", "Heading level 2", () => formatLines(() => "## ", "Subheading")],
    ["H3", "Heading level 3", () => formatLines(() => "### ", "Section")],
    ["Bold", "Bold", () => formatInline("**", "**", "Bold text")],
    ["Italic", "Italic", () => formatInline("*", "*", "Italic text")],
    ["Bullet list", "Bullet list", () => formatLines(() => "- ", "List item")],
    ["Numbered list", "Numbered list", () => formatLines(index => index + ". ", "List item")],
    ["Quote", "Quote", () => formatLines(() => "> ", "Quotation")],
    ["Inline code", "Inline code", () => formatInline("`", "`", "command")],
    ["Code block", "Code block", formatCodeBlock],
    ["Table", "Table", () => insertTemplate("| Feature | Description |\n| --- | --- |\n| Example | Details |")],
    ["Divider", "Divider", () => insertTemplate("---")]
];

for (const [index, [label, description, action]] of tools.entries()) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.setAttribute("aria-label", description);
    button.tabIndex = index === 0 ? 0 : -1;
    button.addEventListener("click", action);
    toolbar.appendChild(button);
}

toolbar.addEventListener("keydown", (event) => {
    const buttons = [...toolbar.querySelectorAll("button")];
    const current = buttons.indexOf(event.target);
    if (current < 0) return;
    const next = {
        ArrowLeft: (current + buttons.length - 1) % buttons.length,
        ArrowRight: (current + 1) % buttons.length,
        Home: 0,
        End: buttons.length - 1
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    buttons.forEach((button, index) => { button.tabIndex = index === next ? 0 : -1; });
    buttons[next].focus();
});

content.addEventListener("keydown", (event) => {
    if ((!event.ctrlKey && !event.metaKey) || event.altKey || event.shiftKey) return;
    const key = event.key.toLowerCase();
    if (key === "b" || key === "i") {
        event.preventDefault();
        const marker = key === "b" ? "**" : "*";
        formatInline(marker, marker, key === "b" ? "Bold text" : "Italic text");
    }
});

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
    "Offline Queue",
    "Inquiries",
    "Activity Logs"
];

const sidebar = document.querySelector("aside");
const navTitle = document.createElement("h3");
navTitle.textContent = "Editorial Studio";
sidebar.replaceChildren(navTitle);

let navigationRequest = 0;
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
    const sequence = ++navigationRequest;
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
    revisionHistory.hidden = page !== "Revision History";

    pagePanel.hidden = [
        "Draft Articles",
        "Revision History"
    ].includes(page);

    pagePanel.replaceChildren();
    library.hidden = editorSection.hidden;
    if (page === "Draft Articles" && saved && !busy) {
        refreshReview().catch(() => { publish.disabled = true; });
    }

    if (page === "Dashboard" || page === "Activity Logs" || page === "Source Library") {
        try {
            const overview = await request("/api/studio-overview");
            if (sequence !== navigationRequest) return;
            if (page === "Source Library") {
                addText(pagePanel, "h2", "Source intake");
                addText(pagePanel, "p", "Read-only Drive integration is disconnected in this workspace.");
                if (overview.sample_sources) {
                    addText(pagePanel, "h3", "Sample sources");
                    const examples = document.createElement("ul");
                    examples.className = "studio-rows";
                    for (const name of ["Queue capacity planning notes · Markdown", "Lab inventory · Spreadsheet",
                                        "Synthetic switch cabinet · Photograph"]) addText(examples, "li", name);
                    pagePanel.appendChild(examples);
                    const lesson = overview.synthetic_intake?.lesson_preview;
                    if (lesson) {
                        addText(pagePanel, "h3", lesson.title);
                        addText(pagePanel, "p", "Private fixture · Review required · Source revision " + lesson.evidence_revision);
                        addText(pagePanel, "p", lesson.claim);
                        addText(pagePanel, "p", lesson.exercise);
                    }
                    const candidates = document.createElement("div");
                    pagePanel.appendChild(candidates);
                    const render = entries => {
                        candidates.replaceChildren();
                        addText(candidates, "h3", "Sample relationship review");
                        for (const entry of entries) {
                            const row = document.createElement("section");
                            candidates.appendChild(row);
                            addText(row, "p", entry.kind.replaceAll("_", " ") + " · " + entry.status);
                            if (entry.kind !== "conflicting_information" || entry.status !== "inferred") continue;
                            for (const [action, label] of [["verified", "Confirm conflict"], ["rejected", "Dismiss candidate"]]) {
                                const button = addText(row, "button", label);
                                button.type = "button";
                                button.addEventListener("click", async () => {
                                    if (sequence !== navigationRequest || !csrfToken) return;
                                    for (const control of row.querySelectorAll("button")) control.disabled = true;
                                    try {
                                        const choices = await request("/api/demo-enrichment", {
                                            method: "POST", headers: {"Content-Type": "application/json"},
                                            body: JSON.stringify({id: entry.id, count: entry.count, status: action})
                                        });
                                        if (sequence === navigationRequest && csrfToken) render(choices);
                                    } catch {
                                        if (sequence === navigationRequest && csrfToken) {
                                            addText(row, "p", "Review could not be saved. Reopen Source Library to refresh.");
                                        }
                                    }
                                });
                            }
                        }
                    };
                    const choices = await request("/api/demo-enrichment");
                    if (sequence !== navigationRequest) return;
                    render(choices);
                    const taxonomy = await request("/api/demo-taxonomy");
                    if (sequence !== navigationRequest || !csrfToken) return;
                    const proposalPanel = document.createElement("section");
                    pagePanel.appendChild(proposalPanel);
                    const renderProposal = proposal => {
                        proposalPanel.replaceChildren();
                        addText(proposalPanel, "h3", "Private taxonomy proposal");
                        addText(proposalPanel, "p", proposal.label + " · " + proposal.outcome);
                        addText(proposalPanel, "p", proposal.rationale);
                        if (proposal.outcome !== "proposed") return;
                        for (const [outcome, label] of [["verified", "Verify proposal"], ["rejected", "Reject proposal"]]) {
                            const button = addText(proposalPanel, "button", label);
                            button.type = "button";
                            button.addEventListener("click", async () => {
                                if (sequence !== navigationRequest || !csrfToken) return;
                                for (const control of proposalPanel.querySelectorAll("button")) control.disabled = true;
                                try {
                                    const updated = await request("/api/demo-taxonomy", {
                                        method: "POST", headers: {"Content-Type": "application/json"},
                                        body: JSON.stringify({count: proposal.count, outcome})
                                    });
                                    if (sequence === navigationRequest && csrfToken) renderProposal(updated);
                                } catch {
                                    if (sequence === navigationRequest && csrfToken) {
                                        addText(proposalPanel, "p", "Review unavailable. Reopen the source library to reload.");
                                    }
                                }
                            });
                        }
                    };
                    renderProposal(taxonomy);
                }
            } else {
                addText(pagePanel, "h2", page === "Dashboard" ? "Recent drafts" : "Recent workspace activity");
                const count = metrics.querySelectorAll("strong");
                count[0].textContent = overview.draft_count;
                count[1].textContent = overview.review_count;
                const list = document.createElement("ul");
                list.className = "studio-rows";
                if (page === "Dashboard") {
                    for (const item of overview.latest) addText(list, "li", item.title + " · Revision " + item.revision);
                } else {
                    const activity = await request("/api/studio-activity");
                    if (sequence !== navigationRequest) return;
                    for (const item of activity) {
                        addText(list, "li", item.kind + " · Revision " + item.revision + " · " + item.occurred_at + " UTC");
                    }
                }
                pagePanel.appendChild(list);
                if (page === "Activity Logs" && overview.synthetic_intake) {
                    addText(pagePanel, "h2", "Sample intake runs");
                    const runs = document.createElement("ol");
                    runs.className = "studio-rows";
                    for (const run of overview.synthetic_intake.runs) {
                        addText(runs, "li", run.completed + " completed · " + run.transient_failure
                            + " temporary failures · " + run.retry_deferred + " deferred retries");
                    }
                    pagePanel.appendChild(runs);
                    addText(pagePanel, "p", "Fixture coverage: " + overview.synthetic_intake.dimensions_in_fixture
                        + " knowledge dimensions · " + (overview.synthetic_intake.duplicate_verified ? "exact duplicate verified" : "duplicate held")
                        + " · " + (overview.synthetic_intake.conflict_candidate ? "conflicting revision flagged" : "no conflict candidate"));
                    const summary = overview.synthetic_intake.classification;
                    addText(pagePanel, "p", "Sample classification: " + summary.classified + " classified · "
                        + summary.ambiguous + " ambiguous · " + summary.unclassified + " unclassified · "
                        + summary.held_evidence + " held for evidence review");
                }
            }
        } catch {
            if (sequence === navigationRequest && csrfToken) addText(pagePanel, "p", "Workspace summary unavailable.");
        }
    } else if (page === "Published Articles" || page === "Media Library") {
        const releases = page === "Published Articles";
        addText(pagePanel, "h2", releases ? "Staged release packages" : "Private media catalog");
        addText(pagePanel, "p", releases ? "Packages in this view remain private." : "Manage captions, alternative text and synthetic raster imports.");
        if (!releases) {
            const manage = addText(pagePanel, "a", "Open media catalog");
            manage.href = "/catalog.html";
        }
        const result = await request(releases ? "/api/staged-releases" : "/api/catalog-items?kind=media");
        if (sequence !== navigationRequest) return;
        const items = releases ? result.map(entry => entry.title + " · " + entry.path)
            : result.items.map(entry => entry.item_key + " · Revision " + entry.revision);
        const list = document.createElement("ul");
        list.className = "studio-rows";
        for (const [index, item] of items.entries()) {
            const row = document.createElement("li");
            list.appendChild(row);
            addText(row, "span", item);
            if (releases && result[index].preview_synchronized) {
                addText(row, "small", " · Synchronized to the private preview");
            }
        }
        if (!items.length) addText(pagePanel, "p", releases ? "No packages have been staged." : "No private media descriptors yet.");
        else pagePanel.appendChild(list);
        if (releases) {
            const index = await request("/api/preview-index");
            if (sequence !== navigationRequest || !csrfToken) return;
            const panel = document.createElement("section");
            pagePanel.appendChild(panel);
            const renderIndex = state => {
                panel.replaceChildren();
                addText(panel, "h3", "Master Content Index rehearsal");
                for (const entry of state.entries) {
                    addText(panel, "p", entry.title + " · " + entry.status + " · Revision " + entry.revision);
                }
                if (state.sample_controls && result.some(entry => entry.preview_synchronized)) {
                    const current = state.entries.find(entry => entry.canonical_path === "/blog/sample-routing-validation/");
                    const archive = current?.status === "preview";
                    const label = archive ? "Archive sample index entry" : "Synchronize sample index";
                    const control = addText(panel, "button", label);
                    control.type = "button";
                    control.addEventListener("click", async () => {
                        if (sequence !== navigationRequest || !csrfToken || !window.confirm(label + "?")) return;
                        control.disabled = true;
                        try {
                            const updated = await request("/api/demo-index", {
                                method: "POST", headers: {"Content-Type": "application/json"},
                                body: JSON.stringify({confirmed: true, generation: current?.generation ?? 0, archived: archive})
                            });
                            if (sequence === navigationRequest && csrfToken) renderIndex(updated);
                        } catch {
                            if (sequence === navigationRequest && csrfToken) {
                                addText(panel, "p", "Index change unavailable. Reopen the release view to retry.");
                                control.disabled = false;
                            }
                        }
                    });
                }
            };
            renderIndex(index);
        }

    } else if (page === "Inquiries") {
        const show = entries => {
            pagePanel.replaceChildren();
            addText(pagePanel, "h2", "Private inquiry review");
            if (!entries.length) addText(pagePanel, "p", "No local inquiry records.");
            for (const entry of entries) {
                const row = document.createElement("section");
                pagePanel.appendChild(row);
                addText(row, "h3", entry.subject);
                addText(row, "p", entry.topic + " · " + entry.status);
                if (entry.status === "archived") continue;
                const next = entry.status === "new" ? "reviewed" : "archived";
                const button = addText(row, "button", next === "reviewed" ? "Mark inquiry reviewed" : "Archive inquiry");
                button.type = "button";
                button.addEventListener("click", async () => {
                    if (sequence !== navigationRequest || !csrfToken) return;
                    button.disabled = true;
                    try {
                        const updated = await request("/api/inquiries", {
                            method: "POST", headers: {"Content-Type": "application/json"},
                            body: JSON.stringify({id: entry.id, revision: entry.revision, status: next})
                        });
                        if (sequence === navigationRequest && csrfToken) show(updated);
                    } catch {
                        if (sequence === navigationRequest && csrfToken) {
                            addText(row, "p", "Inquiry could not be changed. Reopen this section to reload.");
                        }
                    }
                });
            }
        };
        const entries = await request("/api/inquiries");
        if (sequence === navigationRequest && csrfToken) show(entries);
    } else if (page === "Offline Queue") {
        const queue = await request("/api/offline-queue");
        if (sequence !== navigationRequest || !csrfToken) return;
        addText(pagePanel, "h2", "Offline processing queue");
        addText(pagePanel, "p", "Work runs only when explicitly invoked.");
        if (queue.enabled) {
            const totals = document.createElement("ul");
            totals.className = "studio-rows";
            for (const [state, count] of Object.entries(queue.counts)) {
                addText(totals, "li", state.replaceAll("_", " ") + " · " + count);
            }
            pagePanel.appendChild(totals);
            addText(pagePanel, "h3", "Tasks and attempts");
            const tasks = document.createElement("ul");
            tasks.className = "studio-rows";
            for (const task of queue.tasks) {
                const date = new Date((task.expires_at ?? task.due_at) * 1000);
                const when = Number.isFinite(date.getTime()) ? date.toISOString() : "out of date range";
                const timing = task.status === "queued" ? " · due " + when
                    : task.status === "leased" ? " · lease ends " + when : "";
                addText(tasks, "li", task.task_id.slice(0, 8) + " · " + task.status.replaceAll("_", " ")
                    + " · " + task.attempts + (task.attempts === 1 ? " attempt" : " attempts") + timing);
            }
            pagePanel.appendChild(tasks);
            addText(pagePanel, "h3", "Recent queue events");
            const events = document.createElement("ol");
            events.className = "studio-rows";
            for (const entry of queue.events) {
                addText(events, "li", entry.event.replaceAll("_", " ") + " · " + entry.task_id.slice(0, 8));
            }
            pagePanel.appendChild(events);
        } else {
            addText(pagePanel, "p", "No offline queue is attached to this workspace.");
        }
    } else if (page === "Revision History") {
        await loadHistory();

    } else if (page === "Review Queue") {
        await renderReviewQueue(sequence);

    } else if (page === "Website Settings") {
        await renderWebsiteSettings(sequence);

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
        if (settingsBusy) return;
        const task = navigate(page);
        const sequence = navigationRequest;
        task.catch(() => {
            if (sequence !== navigationRequest || !csrfToken) return;
            pagePanel.hidden = false;
            pagePanel.textContent = "Unable to load section.";
        });
    });

    sidebar.appendChild(button);
}
const catalogLink = document.createElement("a");
catalogLink.className = "nav-button";
catalogLink.href = "/catalog.html";
catalogLink.textContent = "Private Content Catalog";
sidebar.appendChild(catalogLink);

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
let articlesRequest = 0;

function canSwitchArticle() {
    if (busy || revision === null) return false;

    if (!saved || visualSyncFailed ||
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
    const sequence = ++articlesRequest;
    const results = await request("/api/drafts");
    if (sequence !== articlesRequest) return;
    articles = results;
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
    save.disabled = locked || visualSyncFailed;
    visualModeButton.disabled = locked;
    restoreVisualButton.disabled = locked;
    visualContent.contentEditable = String(visualMode && !locked);
    for (const control of visualControls.querySelectorAll("select, button")) {
        control.disabled = locked;
    }
    newArticle.disabled = locked;
    previewButton.disabled = locked;
    for (const control of toolbar.querySelectorAll("button")) {
        control.disabled = locked;
    }
    publish.disabled = true;
}

async function switchArticle(id) {
    lockEditor(true);

    try {
        const draft = await request("/api/draft?id=" + id);

        applyDraft(draft);
        hidePreview();
        revisionHistory.replaceChildren();

        await loadHistory();
        await refreshArticleList();

    } catch {
        status.textContent = "Unable to load article";

    } finally {
        if (csrfToken) {
            lockEditor(false);
            refreshReview().catch(() => { publish.disabled = true; });
        }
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
        hidePreview();
        revisionHistory.replaceChildren();

        await loadHistory();
        await refreshArticleList();

        title.focus();

    } catch (error) {
        status.textContent = error.message;

    } finally {
        if (csrfToken) {
            lockEditor(false);
            refreshReview().catch(() => { publish.disabled = true; });
        }
    }
});

window.addEventListener("beforeunload", event => {
    if (revision !== null && (!saved || visualSyncFailed)) {
        event.preventDefault();
        event.returnValue = "";
    }
});

// Only the supported Markdown subset may enter the editable DOM.
function escapeVisualText(value) {
    return value.replace(/[\\`*_\[\]<>~&|]/g, "\\$&");
}

function safeVisualReference(kind, label, target) {
    if (!label.trim() || label.length > 300 || /[\\`*_\[\]<>~&|\r\n]/.test(label)
            || !target || target.length > 1024 || /[\s\\<>()]/.test(target)) return false;
    if (kind === "image") return /^\/api\/private-raster\?id=[a-f0-9]{64}$/.test(target);
    if (/^\/(?:[a-z0-9]+(?:-[a-z0-9]+)*\/)*(?:#[a-z0-9-]+)?$/.test(target)) return true;
    if (!target.startsWith("https://")) return false;
    try {
        const url = new URL(target);
        return Boolean(url.hostname && !url.username && !url.password);
    } catch {
        return false;
    }
}

function referenceNode(kind, label, target) {
    if (!safeVisualReference(kind, label, target)) return null;
    const element = document.createElement(kind === "image" ? "img" : "span");
    element.dataset.reference = kind;
    element.dataset.target = target;
    if (kind === "image") {
        element.alt = label;
        element.src = target;
        element.draggable = false;
    } else {
        // Deliberately inert. Editing a draft never navigates to an external destination.
        element.textContent = label;
    }
    return element;
}

function visualMarkdown(root) {
    function inline(node) {
        if (node.nodeType === Node.TEXT_NODE) {
            return escapeVisualText(node.textContent.replace(/\u00a0/g, " "));
        }
        const reference = node.dataset?.reference;
        if (reference === "link" || reference === "image") {
            const image = reference === "image";
            const label = image ? node.getAttribute("alt") : node.textContent;
            const target = node.dataset.target;
            if (node.nodeName !== (image ? "IMG" : "SPAN") || typeof label !== "string"
                    || !safeVisualReference(reference, label, target)
                    || (image ? node.getAttribute("src") !== target
                              : Array.from(node.childNodes).some(child => child.nodeType !== Node.TEXT_NODE))) {
                throw new Error("Unsupported reference");
            }
            return (image ? "!" : "") + "[" + label + "](" + target + ")";
        }
        const body = () => Array.from(node.childNodes, inline).join("");
        if (node.nodeName === "BR" && node.parentNode.childNodes.length === 1) return "";
        if (["B", "STRONG"].includes(node.nodeName)) return "**" + body() + "**";
        if (["I", "EM"].includes(node.nodeName)) return "*" + body() + "*";
        if (node.nodeName === "CODE" && /^[^`\r\n]+$/.test(node.textContent)) {
            return "`" + node.textContent + "`";
        }
        throw new Error("Unsupported inline formatting");
    }
    function paragraph(node) {
        return Array.from(node.childNodes, inline).join("")
            .replace(/^(\s*)([#>]|[+-](?=\s)|\d+\.(?=\s))/, (_, spaces, marker) =>
                spaces + (marker.endsWith(".") ? marker.slice(0, -1) + "\\." : "\\" + marker));
    }
    function markdownTable(table) {
        const separator = table.dataset.separator;
        const [head, body] = table.children;
        if (!separator || table.children.length !== 2 || head?.nodeName !== "THEAD"
                || body?.nodeName !== "TBODY" || head.children.length !== 1) {
            throw new Error("Unsupported table structure");
        }
        const columns = separator.split("|").length - 2;
        if (columns < 1 || Array.from(separator.split("|").slice(1, -1)).some(
            marker => !/^:?-{3,}:?$/.test(marker.trim()))) {
            throw new Error("Unsupported table separators");
        }
        function rowText(row, kind) {
            if (row?.nodeName !== "TR" || row.children.length !== columns) throw new Error("Table column mismatch");
            return "| " + Array.from(row.children, cell => {
                if (cell.nodeName !== kind || cell.colSpan !== 1 || cell.rowSpan !== 1) {
                    throw new Error("Unsupported table cell");
                }
                const value = Array.from(cell.childNodes, inline).join("");
                if (/[|\r\n]/.test(value)) throw new Error("Unsupported table cell text");
                return value;
            }).join(" | ") + " |";
        }
        return [rowText(head.firstElementChild, "TH"), separator,
                ...Array.from(body.children, row => rowText(row, "TD"))].join("\n");
    }
    try {
        const blocks = [];
        let pending = [];
        for (const node of root.childNodes) {
            const tag = node.nodeName;
            const heading = /^H([1-6])$/.exec(tag);
            if (["P", "DIV", "BLOCKQUOTE", "UL", "OL", "PRE", "TABLE"].includes(tag) || heading) {
                if (pending.length) blocks.push(paragraph({ childNodes: pending }));
                pending = [];
                if (tag === "TABLE") {
                    blocks.push(markdownTable(node));
                } else if (tag === "PRE") {
                    const opener = node.dataset.fenceOpen;
                    const closer = node.dataset.fenceClose;
                    const code = node.firstChild;
                    if (!opener || !closer || node.childNodes.length !== 1 || code?.nodeName !== "CODE"
                            || Array.from(code.childNodes).some(child => child.nodeType !== Node.TEXT_NODE)) {
                        throw new Error("Unsupported code formatting");
                    }
                    const body = code.textContent;
                    const length = opener.trimStart().match(/^`+/)[0].length;
                    const closing = new RegExp("^(?: {0,3})`{" + length + ",}\\s*$");
                    if (body.split("\n").some(line => closing.test(line))) throw new Error("Code contains its delimiter");
                    const middle = body || node.dataset.empty !== "true" ? body + "\n" : "";
                    blocks.push(opener + "\n" + middle + closer);
                } else if (tag === "UL" || tag === "OL") {
                    const start = tag === "OL" ? Number(node.getAttribute("start") || 1) : 1;
                    const items = Array.from(node.childNodes, (item, index) => {
                        if (item.nodeName !== "LI") throw new Error("Unsupported list");
                        return (tag === "UL" ? "- " : (start + index) + ". ") + paragraph(item);
                    });
                    blocks.push(items.join("\n"));
                } else {
                    const prefix = heading ? "#".repeat(Number(heading[1])) + " " : tag === "BLOCKQUOTE" ? "> " : "";
                    blocks.push(prefix + paragraph(node));
                }
            } else {
                pending.push(node);
            }
        }
        if (pending.length) blocks.push(paragraph({ childNodes: pending }));
        return blocks.join("\n\n");
    } catch {
        return null;
    }
}

function exitVisualMode() {
    visualMode = false;
    visualSyncFailed = false;
    visualRange = null;
    visualContent.contentEditable = "false";
    visualContent.replaceChildren();
    visualSource.hidden = true;
    markdownSource.hidden = false;
    visualModeButton.setAttribute("aria-pressed", "false");
    restoreVisualButton.hidden = true;
    visualStatus.textContent = "";
    save.disabled = busy;
}

function prepareVisualMode() {
    const leading = content.value.match(/^\n*/)[0];
    const rest = content.value.slice(leading.length);
    const trailing = rest.match(/\n*$/)[0];
    const core = rest.slice(0, rest.length - trailing.length);
    const rendered = renderMarkdown(core, 0);
    if (rendered.dataset.visualUnsupported || visualMarkdown(rendered) !== core) {
        visualStatus.textContent = "This draft contains Markdown outside the visual editor’s supported formats. Continue editing in Markdown.";
        return;
    }
    visualEnvelope = { leading, trailing };
    visualMode = true;
    visualContent.replaceChildren(...rendered.childNodes);
    visualContent.contentEditable = String(!busy);
    visualSource.hidden = false;
    markdownSource.hidden = true;
    visualModeButton.setAttribute("aria-pressed", "true");
    visualStatus.textContent = "Visual editing is active. Changes are saved as Markdown.";
}

function syncVisual() {
    if (!visualMode || busy) return;
    const raw = visualMarkdown(visualContent);
    const core = raw?.replace(/^\n+|\n+$/g, "");
    visualSyncFailed = core == null || visualMarkdown(renderMarkdown(core, 0)) !== core;
    restoreVisualButton.hidden = !visualSyncFailed;
    save.disabled = visualSyncFailed;
    if (visualSyncFailed) {
        invalidate();
        visualStatus.textContent = "This edit cannot be saved as Markdown. Undo it or restore the last synced draft.";
        return;
    }
    const markdown = visualEnvelope.leading + raw + visualEnvelope.trailing;
    if (markdown !== content.value) {
        content.value = markdown;
        invalidate();
    }
    visualStatus.textContent = "Visual editing is active. Changes are saved as Markdown.";
}

visualModeButton.addEventListener("click", () => {
    if (visualMode && !visualSyncFailed) {
        exitVisualMode();
        content.focus();
    } else if (!visualMode) {
        prepareVisualMode();
        if (visualMode) visualContent.focus();
    }
});

restoreVisualButton.addEventListener("click", () => {
    exitVisualMode();
    prepareVisualMode();
    if (visualMode) visualContent.focus();
});

document.addEventListener("selectionchange", () => {
    const selection = window.getSelection();
    if (visualMode && selection.rangeCount && visualContent.contains(selection.anchorNode) &&
            visualContent.contains(selection.focusNode)) {
        visualRange = selection.getRangeAt(0).cloneRange();
    }
});

function visualCommand(command, value = null) {
    if (!visualMode || busy) return;
    visualContent.focus();
    if (visualRange && visualContent.contains(visualRange.commonAncestorContainer)) {
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(visualRange);
    }
    document.execCommand("styleWithCSS", false, false);
    document.execCommand(command, false, value);
    syncVisual();
}

for (const button of visualControls.querySelectorAll("button[data-command]")) {
    button.addEventListener("mousedown", event => event.preventDefault());
    button.addEventListener("click", () => visualCommand(button.dataset.command));
}
visualBlockFormat.addEventListener("change", () => {
    if (visualBlockFormat.value) visualCommand("formatBlock", visualBlockFormat.value);
    visualBlockFormat.value = "";
});

for (const button of visualControls.querySelectorAll("button[data-reference-kind]")) {
    button.addEventListener("mousedown", event => event.preventDefault());
    button.addEventListener("click", () => {
        if (!visualMode || busy || visualSyncFailed || !visualRange
                || !visualContent.contains(visualRange.commonAncestorContainer)) return;
        const range = visualRange.cloneRange();
        const anchor = range.startContainer.nodeType === Node.TEXT_NODE
            ? range.startContainer.parentElement : range.startContainer;
        const chosen = range.startContainer === range.endContainer && range.endOffset === range.startOffset + 1
            ? anchor.childNodes[range.startOffset] : null;
        const existing = anchor.closest?.("[data-reference]")
            || (chosen?.matches?.("[data-reference]") ? chosen : null);
        const kind = button.dataset.referenceKind;
        if (existing && existing.dataset.reference !== kind) return;
        if (!existing && range.startContainer !== range.endContainer) {
            visualStatus.textContent = "Place the cursor within one text block before inserting.";
            return;
        }
        const label = window.prompt(kind === "image" ? "Image alternative text" : "Link text",
            existing ? (kind === "image" ? existing.alt : existing.textContent) : range.toString());
        if (label === null) return;
        const target = window.prompt(kind === "image" ? "Private raster path" : "HTTPS or internal link",
            existing?.dataset.target || "");
        if (target === null) return;
        const element = referenceNode(kind, label, target);
        if (!element) {
            visualStatus.textContent = "This label or destination is outside the supported visual formats.";
            return;
        }
        if (existing) existing.replaceWith(element);
        else {
            range.deleteContents();
            range.insertNode(element);
        }
        range.setStartAfter(element);
        range.collapse(true);
        visualContent.focus();
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        syncVisual();
    });
}

visualContent.addEventListener("input", syncVisual);
visualContent.addEventListener("paste", event => {
    event.preventDefault();
    if (!visualMode || busy) return;
    const value = event.clipboardData?.getData("text/plain") || "";
    if (value) document.execCommand("insertText", false, value);
});
visualContent.addEventListener("drop", event => event.preventDefault());
visualContent.addEventListener("beforeinput", event => {
    if (["insertFromPaste", "insertFromDrop", "insertLineBreak"].includes(event.inputType) ||
        (event.inputType.startsWith("format") && !["formatBold", "formatItalic"].includes(event.inputType))) {
        event.preventDefault();
    }
});

// Safe Markdown preview using DOM elements.
const inlineEscape = /\\([\\`*_\[\]<>~&|#.+-])/g;

function renderMarkdown(markdown, headingOffset = 2) {
    const root = document.createElement("div");
    root.className = "rendered-article";

    const lines = markdown.split(/\r?\n/);

    function inline(parent, value) {
        const pattern = /\\[\\`*_\[\]<>~&|#.+-]|`[^`]+`|!?\[[^\[\]\r\n]+\]\([^\s()]+\)|\*\*\*(?:\\.|[^*\\])+\*\*\*|\*\*(?:\\.|[^*\\])+\*\*|\*(?:\\.|[^*\\])+\*/g;
        let cursor = 0;
        for (const match of value.matchAll(pattern)) {
            parent.append(document.createTextNode(value.slice(cursor, match.index)));
            const token = match[0];
            if (token.startsWith("\\")) {
                parent.append(document.createTextNode(token.slice(1)));
            } else if (token.startsWith("`")) {
                addText(parent, "code", token.slice(1, -1));
            } else if (token.startsWith("[") || token.startsWith("![")) {
                const [, marker, label, target] = /^(!?)\[([^\]]+)\]\(([^)]+)\)$/.exec(token);
                parent.append(referenceNode(marker ? "image" : "link", label, target)
                              || document.createTextNode(token));
            } else if (token.startsWith("***")) {
                const strong = document.createElement("strong");
                addText(strong, "em", token.slice(3, -3).replace(inlineEscape, "$1"));
                parent.appendChild(strong);
            } else {
                const bold = token.startsWith("**");
                const width = bold ? 2 : 1;
                addText(parent, bold ? "strong" : "em", token.slice(width, -width).replace(inlineEscape, "$1"));
            }
            cursor = match.index + token.length;
        }
        parent.append(document.createTextNode(value.slice(cursor)));
    }

    let i = 0;

    while (i < lines.length) {
        const line = lines[i];

        if (!line.trim()) {
            i++;
            continue;
        }

        const fence = line.match(/^ {0,3}(`{3,})[^`]*$/);
        if (fence) {
            const close = new RegExp("^ {0,3}`{" + fence[1].length + ",}\\s*$");
            const pre = document.createElement("pre");
            const code = document.createElement("code");
            const buffer = [];

            i++;

            while (i < lines.length && !close.test(lines[i])) {
                buffer.push(lines[i++]);
            }

            if (i < lines.length) {
                pre.dataset.fenceOpen = line;
                pre.dataset.fenceClose = lines[i++];
                pre.dataset.empty = String(buffer.length === 0);
            }

            code.textContent = buffer.join("\n");
            pre.appendChild(code);
            root.appendChild(pre);
            continue;
        }

        if (/^(?: {4}|\t|=+\s*$)/.test(line)) root.dataset.visualUnsupported = "true";
        const heading = line.match(/^(#{1,6})\s+(.+)$/);

        if (heading) {
            const level = Math.min(6, heading[1].length + headingOffset);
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
            table.dataset.separator = lines[i + 1];

            function addRow(value, container, tag) {
                const row = document.createElement("tr");

                for (const cell of value.split("|").slice(1, -1)) {
                    const element = document.createElement(tag);
                    if (tag === "th") element.scope = "col";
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
            if (numbered) {
                list.start = Number(line.match(/^\d+/)[0]);
            }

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
                if (csrfToken) {
                    lockEditor(false);
                    await refreshReview().catch(() => { publish.disabled = true; });
                }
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

async function renderReviewQueue(sequence) {
    const queue = await request("/api/review-queue");

    if (sequence !== navigationRequest) {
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

// Private website configuration editor.
let settingsDraft = null;
let settingsDirty = false;
let settingsBusy = false;

async function renderWebsiteSettings(sequence, { reload = false, useSaved = false } = {}) {
    // Keep unsaved edits tied to their original base revision when navigating.
    if (reload || (!settingsDirty && !useSaved)) {
        const record = await request("/api/settings");
        if (sequence !== navigationRequest) return;
        settingsDraft = record;
        settingsDirty = false;
    }
    if (sequence !== navigationRequest) return;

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

    notice.setAttribute("role", "status");
    if (settingsDirty) notice.textContent = "Unsaved configuration changes";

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
    saveSettings.type = "button";
    saveSettings.textContent = "Save Settings";

    const resetSettings = document.createElement("button");
    resetSettings.type = "button";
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

    function lockSettings(locked) {
        settingsBusy = locked;
        for (const input of [...Object.values(inputs), saveSettings, resetSettings]) {
            input.disabled = locked;
        }
        for (const button of sidebar.querySelectorAll("button")) {
            button.disabled = locked;
        }
    }

    saveSettings.addEventListener("click", async () => {
        if (settingsBusy || sequence !== navigationRequest) return;
        lockSettings(true);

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
            // The POST returned the authoritative revision. A second GET can
            // fail or return a different revision, so render directly from it.
            await renderWebsiteSettings(sequence, { reload: false, useSaved: true });

        } catch (error) {
            if (notice.isConnected) {
                notice.textContent = error.message + (settingsDirty ? " · Edits retained." : "");
            }
        } finally {
            if (sequence === navigationRequest) lockSettings(false);
        }
    });

    resetSettings.addEventListener("click", async () => {
        if (settingsBusy) return;

        if (!window.confirm(
            "Discard unsaved configuration changes?"
        )) return;

        lockSettings(true);
        try {
            await renderWebsiteSettings(sequence, { reload: true });
        } catch {
            if (notice.isConnected) notice.textContent = "Unable to reload settings · Edits retained.";
        } finally {
            if (sequence === navigationRequest) lockSettings(false);
        }
    });

    pagePanel.append(form, actions);

    addText(pagePanel, "h2", "Website Preview");
    pagePanel.appendChild(previewBox);

    updatePreview();

    addText(pagePanel, "h2", "Configuration History");

    let versions;
    try {
        versions = await request("/api/settings-history");
    } catch {
        if (sequence === navigationRequest && pagePanel.contains(form)) {
            addText(pagePanel, "p", "Unable to load configuration history.");
        }
        return;
    }
    if (sequence !== navigationRequest || !pagePanel.contains(form)) return;

    for (const version of versions) {
        const row = document.createElement("div");
        row.className = "revision-row";

        addText(row, "strong", "Revision " + version.revision);
        addText(row, "small", version.created_at + " UTC");

        const restore = document.createElement("button");
        restore.type = "button";
        restore.textContent = "Restore Settings";

        restore.addEventListener("click", () => {
            if (settingsBusy || sequence !== navigationRequest) return;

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

function clearSession(message) {
    ++sessionEpoch;
    ++navigationRequest;
    ++historyRequest;
    ++articlesRequest;
    ++reviewRequest;
    csrfToken = null;
    demoReleaseDraft = null;
    revision = null;
    activeDraftId = 1;
    saved = null;
    articles = [];
    settingsDraft = null;
    settingsDirty = false;
    settingsBusy = false;
    workspace.hidden = true;
    signInPanel.hidden = false;
    signOut.hidden = true;
    signIn.disabled = false;
    exitVisualMode();
    title.value = "";
    content.value = "";
    searchInput.value = "";
    status.textContent = "Loading private draft";
    lockEditor(true);
    for (const button of sidebar.querySelectorAll("button")) {
        button.disabled = false;
    }
    hidePreview();
    preview.replaceChildren();
    revisionHistory.replaceChildren();
    reviewPanel.replaceChildren();
    articleList.replaceChildren();
    for (const counter of metrics.querySelectorAll("strong")) counter.textContent = "0";
    pagePanel.replaceChildren();
    ownerSecret.value = "";
    authStatus.textContent = message;
    ownerSecret.focus();
}

function openSession(session) {
    if (!session.authenticated || typeof session.csrf_token !== "string" || !session.csrf_token) {
        clearSession("Sign in to open the studio.");
        return;
    }

    ++sessionEpoch;
    csrfToken = session.csrf_token;
    demoReleaseDraft = session.demo_release_draft ?? null;
    ownerSecret.value = "";
    authStatus.textContent = "";
    signInPanel.hidden = true;
    signOut.hidden = false;
    workspace.hidden = false;
    signOut.focus();
    initialize();
    navigate("Dashboard").catch(() => {});
    refreshArticleList().catch(() => {
        if (csrfToken) addText(articleList, "p", "Unable to load article library.");
    });
}

document.getElementById("sign-in-form").addEventListener("submit", async event => {
    event.preventDefault();
    if (signIn.disabled) return;
    const ownerSecretValue = ownerSecret.value;
    ownerSecret.value = "";
    signIn.disabled = true;
    authStatus.textContent = "Signing in…";
    try {
        const session = await request("/api/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ owner_secret: ownerSecretValue })
        });
        openSession(session);
    } catch {
        authStatus.textContent = "Unable to sign in. Check the owner secret or try again later.";
        ownerSecret.focus();
    } finally {
        signIn.disabled = false;
    }
});

signOut.addEventListener("click", async () => {
    if (!csrfToken || signOut.disabled) return;
    const unsaved = (revision !== null && !saved) || visualSyncFailed || settingsDirty;
    if (unsaved && !window.confirm("Discard unsaved changes and sign out?")) return;
    signOut.disabled = true;
    try {
        await request("/api/logout", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: "{}"
        });
        clearSession("Signed out.");
    } catch {
        if (csrfToken) {
            status.textContent = "Unable to confirm sign-out. Try again.";
        }
    } finally {
        signOut.disabled = false;
    }
});

request("/api/session").then(openSession).catch(() => {
    clearSession("Unable to check the local session. Try signing in.");
});
