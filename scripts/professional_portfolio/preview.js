"use strict";

const filter = document.querySelector("#dimension");
const inquiryDimension = document.querySelector("#inquiry-dimension");
const cards = [...document.querySelectorAll("#cases .case")];
const count = document.querySelector("#result-count");
const empty = document.querySelector("#empty");
const context = document.querySelector("#context");
const contextTitle = document.querySelector("#context-title");
const status = document.querySelector("#inquiry-status");

for (const option of [...filter.options].slice(1)) {
    inquiryDimension.append(option.cloneNode(true));
}

filter.addEventListener("change", () => {
    let visible = 0;
    for (const card of cards) {
        card.hidden = Boolean(filter.value && card.dataset.dimension !== filter.value);
        visible += Number(!card.hidden);
    }
    empty.hidden = visible > 0;
    count.textContent = visible === 1 ? "1 sample case study." : `${visible} sample case studies.`;
});

for (const link of document.querySelectorAll(".case-inquiry")) {
    link.addEventListener("click", (event) => {
        event.preventDefault();
        const title = document.getElementById(link.dataset.case);
        inquiryDimension.value = link.dataset.dimension;
        contextTitle.textContent = title.textContent;
        context.hidden = false;
        status.textContent = "";
        history.replaceState(null, "", "#work");
        document.querySelector("#work-title").focus();
    });
}

document.querySelector("#clear-context").addEventListener("click", () => {
    contextTitle.textContent = "";
    context.hidden = true;
    status.textContent = "";
    inquiryDimension.focus();
});

inquiryDimension.addEventListener("change", () => {
    contextTitle.textContent = "";
    context.hidden = true;
    status.textContent = "";
});
document.querySelector("#inquiry-type").addEventListener("change", () => {
    status.textContent = "";
});

document.querySelector("#inquiry").addEventListener("submit", (event) => {
    event.preventDefault();
    const type = document.querySelector("#inquiry-type").selectedOptions[0].textContent;
    const dimension = inquiryDimension.selectedOptions[0].textContent;
    const sample = context.hidden ? "" : ` · ${contextTitle.textContent}`;
    status.textContent = `${type} · ${dimension}${sample}. Nothing was sent or saved.`;
});
