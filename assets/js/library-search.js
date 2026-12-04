"use strict";

const controls = document.querySelector("#library-search-controls");
if (controls) {
    const search = document.querySelector("#library-search");
    const dimension = document.querySelector("#library-dimension");
    const summary = document.querySelector("#library-count");
    const entries = Array.from(document.querySelectorAll("[data-library-entry]"), card => [
        card, card.textContent.normalize("NFKC").toLocaleLowerCase()
    ]);
    function update() {
        const terms = search.value.normalize("NFKC").trim().toLocaleLowerCase().split(/\s+/u).filter(Boolean);
        let hasMatches = false;
        for (const [card, text] of entries) {
            const visible = (!dimension.value || card.dataset.dimension === dimension.value)
                && terms.every(term => text.includes(term));
            card.hidden = !visible;
            hasMatches ||= visible;
        }
        summary.textContent = hasMatches ? "Articles found." : "No articles match your search.";
    }
    controls.hidden = false;
    search.addEventListener("input", update);
    dimension.addEventListener("change", update);
    update();
}
