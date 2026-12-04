"use strict";

(() => {
    const dialog = document.getElementById("contact-bibek");
    if (typeof dialog?.showModal !== "function") return;

    const status = dialog.querySelector("[role='status']");
    let trigger;
    for (const link of document.querySelectorAll("[data-contact]")) {
        link.setAttribute("aria-haspopup", "dialog");
        link.addEventListener("click", event => {
            if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            trigger = link;
            status.textContent = "";
            dialog.showModal();
        });
    }
    dialog.querySelector("[data-contact-close]").addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => trigger?.focus());

    if (!navigator.clipboard?.writeText) return;
    for (const button of dialog.querySelectorAll("[data-copy-contact]")) {
        button.hidden = false;
        button.addEventListener("click", async () => {
            status.textContent = "";
            try {
                await navigator.clipboard.writeText(document.getElementById(button.dataset.copyContact).textContent.trim());
                status.textContent = "Copied to clipboard.";
            } catch {
                status.textContent = "Copy is unavailable. Select the contact information to copy it.";
            }
        });
    }
})();
