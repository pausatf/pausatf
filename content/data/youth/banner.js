// The 2010 editions used shorter versions of this same ordered set.
const banners = ["", 12, 2, 3, 4, 6, 7, 8, 9, 11, 14, 15, 13, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25];

for (const link of document.querySelectorAll(".youth-banner[data-banner-count]")) {
    const count = Number(link.dataset.bannerCount);
    if (![14, 17, banners.length].includes(count)) {
        continue;
    }
    const image = new Image(800, 219);
    image.alt = link.textContent;
    image.addEventListener("load", () => link.replaceChildren(image), { once: true });
    const number = banners[Math.floor(Math.random() * count)];
    image.src = `/data/youth/youthbannerC${number}.jpg`;
}
