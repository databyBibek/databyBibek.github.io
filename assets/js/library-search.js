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
        let matches = 0;
        for (const [card, text] of entries) {
            const visible = (!dimension.value || card.dataset.dimension === dimension.value)
                && terms.every(term => text.includes(term));
            card.hidden = !visible;
            matches += Number(visible);
        }
        summary.textContent = matches === 0 ? "No articles match your search."
            : `${matches} ${matches === 1 ? "article" : "articles"}`;
    }
    controls.hidden = false;
    search.addEventListener("input", update);
    dimension.addEventListener("change", update);
    update();
}
