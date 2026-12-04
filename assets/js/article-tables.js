"use strict";

const articleTables = document.querySelectorAll(".post-content table");
for (const [index, table] of Array.from(articleTables).entries()) {
    const region = document.createElement("div");
    region.className = "article-table-region";
    region.setAttribute("role", "region");
    region.setAttribute("aria-label", table.caption?.textContent.trim() || "Article table " + (index + 1));
    table.before(region);
    region.appendChild(table);
    const update = () => {
        if (region.scrollWidth > region.clientWidth) region.tabIndex = 0;
        else region.removeAttribute("tabindex");
    };
    update();
    if ("ResizeObserver" in window) {
        const observer = new ResizeObserver(update);
        observer.observe(region);
        observer.observe(table);
    }
}
