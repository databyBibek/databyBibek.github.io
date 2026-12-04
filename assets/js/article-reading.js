"use strict";

const article = document.querySelector(".post-content");
const toc = document.querySelector(".article-toc");
const headings = article.querySelectorAll("h2[id], h3[id]");
if (headings.length > 1) {
    for (const heading of headings) {
        const link = document.createElement("a");
        link.href = "#" + encodeURIComponent(heading.id);
        link.textContent = heading.textContent;
        const item = document.createElement("li");
        item.className = heading.localName === "h3" ? "toc-nested" : "";
        item.append(link);
        toc.querySelector("ul").append(item);
    }
    toc.hidden = false;
}

if (navigator.clipboard?.writeText) {
    const regions = new Set();
    for (const code of article.querySelectorAll("pre > code")) {
        const region = code.closest(".highlighter-rouge") || code.parentElement;
        if (regions.has(region)) continue;
        regions.add(region);
        const tools = document.createElement("div");
        tools.className = "code-tools";
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = "Copy code";
        const status = document.createElement("span");
        status.role = "status";
        button.addEventListener("click", async () => {
            status.textContent = "";
            try {
                await navigator.clipboard.writeText(code.textContent);
                status.textContent = "Code copied.";
            } catch {
                status.textContent = "Copy unavailable. Select the code to copy it.";
            }
        });
        tools.append(button, status);
        region.before(tools);
    }
}
