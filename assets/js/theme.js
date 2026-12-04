"use strict";

(() => {
    const key = "dbb-reading-theme";
    const root = document.documentElement;
    try {
        if (localStorage.getItem(key) === "light") root.dataset.theme = "light";
    } catch {
        // Dark is usable when storage is unavailable.
    }
    document.addEventListener("DOMContentLoaded", () => {
        const button = document.querySelector(".theme-toggle");
        const update = () => button.setAttribute("aria-pressed", String(root.dataset.theme === "light"));
        if (!button) return;
        update();
        button.hidden = false;
        button.addEventListener("click", () => {
            root.dataset.theme = root.dataset.theme === "light" ? "dark" : "light";
            update();
            try { localStorage.setItem(key, root.dataset.theme); } catch { /* Current page still switches. */ }
        });
    });
})();
