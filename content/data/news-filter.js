"use strict";

const query = document.getElementById("news-query");
const topic = document.getElementById("news-topic");
const count = document.getElementById("news-count");
const notices = Array.from(document.querySelectorAll("#headlines > li"), item => ({
    item,
    text: (item.textContent + " " + (item.querySelector("img")?.alt ?? "")).toLowerCase()
}));

function filterNews() {
    const terms = query.value.trim().toLowerCase().split(/\s+/);
    let visible = 0;
    for (const {item, text} of notices) {
        const inTopic = !topic.value || topic.value === item.dataset.topic;
        item.hidden = !inTopic || !terms.every(term => text.includes(term));
        if (!item.hidden) {
            visible++;
        }
    }
    count.textContent = visible + " of " + notices.length + " notices";
}

query.addEventListener("input", filterNews);
topic.addEventListener("change", filterNews);
document.getElementById("news-clear").addEventListener("click", () => {
    query.value = "";
    topic.value = "";
    filterNews();
    query.focus();
});
filterNews();
document.getElementById("news-filters").hidden = false;
