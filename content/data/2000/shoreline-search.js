"use strict";

const field = document.querySelector("#athlete");
const matches = document.querySelector("#matches");
const finishes = Array.from(document.querySelectorAll("main tbody tr"), row => ({
    row,
    name: row.cells[1].textContent.toLowerCase(),
    number: row.cells[5].textContent
}));

function filterResults() {
    const terms = field.value.trim().toLowerCase().split(/\s+/);
    let visible = 0;
    for (const {row, name, number} of finishes) {
        row.hidden = !terms.every(term => name.includes(term) || number === term);
        if (!row.hidden) {
            visible++;
        }
    }
    matches.textContent = visible + " of " + finishes.length + " results";
}

field.addEventListener("input", filterResults);
document.querySelector("#clear").addEventListener("click", () => {
    field.value = "";
    filterResults();
    field.focus();
});
filterResults();
document.querySelector("#filters").hidden = false;
