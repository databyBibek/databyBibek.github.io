"use strict";

const byId = id => document.getElementById(id);
const status = byId("catalog-status");
const form = byId("catalog");
const fieldset = byId("catalog-fields");
const kind = byId("kind");
const key = byId("key");
const historyMenu = byId("history");
const historyButton = byId("load-history");
const schemas = {
    pages: {title: "Title", markdown: "Markdown", seo_title: "SEO title", description: "SEO description"},
    articles: {seo_title: "SEO title", description: "SEO description", series: "Learning series ID",
               categories: "Category IDs, comma separated", tags: "Tags, comma separated"},
    media: {title: "Title", alt: "Alternative text", caption: "Caption", private_asset_id: "Private asset ID"}
};
let csrf;
let current;
let history = [];
let generation = 0;

function reset() {
    ++generation;
    current = null;
    history = [];
    fieldset.disabled = true;
    historyMenu.disabled = true;
    historyButton.disabled = true;
    historyMenu.replaceChildren();
    byId("fields").replaceChildren();
}

async function request(path, options) {
    const response = await fetch(path, {cache: "no-store", ...options});
    if (response.status === 401) {
        reset();
        form.hidden = true;
        csrf = undefined;
        status.textContent = "Your owner session ended. Sign in from Editorial Studio.";
        throw new Error("session");
    }
    if (!response.ok) throw new Error("request");
    return response.json();
}

function render(payload = {}) {
    const fields = byId("fields");
    fields.replaceChildren();
    for (const [name, label] of Object.entries(schemas[current.kind])) {
        const wrapper = document.createElement("p");
        const input = document.createElement(name === "markdown" ? "textarea" : "input");
        const caption = document.createElement("label");
        input.id = "catalog-" + name;
        input.name = name;
        input.value = Array.isArray(payload[name]) ? payload[name].join(", ") : payload[name] || "";
        caption.htmlFor = input.id;
        caption.textContent = label + " ";
        wrapper.append(caption, input);
        fields.append(wrapper);
    }
}

function show(revisions, item) {
    history = revisions;
    current = {...item, revision: revisions[0]?.revision || 0};
    historyMenu.replaceChildren(...history.map(entry => {
        const option = document.createElement("option");
        option.value = String(entry.revision);
        option.textContent = "Revision " + entry.revision;
        return option;
    }));
    historyMenu.disabled = history.length === 0;
    historyButton.disabled = history.length === 0;
    render(revisions[0]?.payload);
    status.textContent = current.revision ? "Private revision " + current.revision : "New private item.";
    fieldset.disabled = false;
}

kind.addEventListener("change", reset);
key.addEventListener("input", reset);
form.addEventListener("submit", async event => {
    event.preventDefault();
    reset();
    const id = generation;
    const item = {kind: kind.value, key: key.value};
    try {
        const revisions = await request("/api/catalog?" + new URLSearchParams(item));
        if (id === generation) show(revisions, item);
    } catch (_) {
        if (csrf && id === generation) status.textContent = "Could not load this private item.";
    }
});

byId("catalog-save").addEventListener("click", async () => {
    if (!current || fieldset.disabled) return;
    const id = generation;
    const payload = Object.fromEntries([...byId("fields").querySelectorAll("input,textarea")].map(input => [
        input.name, ["categories", "tags"].includes(input.name) ?
            input.value.split(",").map(value => value.trim()).filter(Boolean) : input.value
    ]));
    fieldset.disabled = true;
    try {
        const saved = await request("/api/catalog", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-DBB-CSRF": csrf},
            body: JSON.stringify({...current, payload})
        });
        if (id === generation) show([saved, ...history.filter(item => item.revision !== saved.revision)], current);
    } catch (_) {
        if (csrf && id === generation) {
            status.textContent = "Could not save. Verify fields or reload if another editor changed this item.";
            fieldset.disabled = false;
        }
    }
});

historyButton.addEventListener("click", () => {
    const selected = history.find(item => String(item.revision) === historyMenu.value);
    if (current && selected) {
        render(selected.payload);
        status.textContent = "Past values copied. Saving creates a new private revision.";
    }
});

request("/api/session").then(session => {
    if (!session.authenticated) {
        status.textContent = "Sign in from Editorial Studio to manage private content.";
        return;
    }
    csrf = session.csrf_token;
    form.hidden = false;
    status.textContent = "Load a private item or enter a new key.";
}).catch(() => {
    status.textContent = "Owner session unavailable.";
});
