const launch = document.querySelector('#btnShow');
const availability = document.querySelector('#availability');
const dialog = document.querySelector('#slideshow');
const slide = document.querySelector('#slide');
const caption = document.querySelector('#caption');
const previous = document.querySelector('#previous');
const next = document.querySelector('#next');
const photos = Array.from(document.querySelectorAll('#gallery img'));
let current;

function availablePhotos() {
    return photos.filter(photo => photo.complete && photo.naturalWidth > 0);
}

function show(photo) {
    const available = availablePhotos();
    const position = available.indexOf(photo);
    const copy = photo.cloneNode();
    copy.removeAttribute('id');
    slide.replaceChildren(copy);
    current = photo;
    caption.textContent = `${position + 1} of ${available.length}. ${photo.closest('figure').querySelector('figcaption').textContent}`;
    previous.disabled = available.length < 2;
    next.disabled = available.length < 2;
    if (!dialog.open) {
        dialog.showModal();
    }
}

function advance(step) {
    const available = availablePhotos();
    const position = available.indexOf(current);
    show(available[(position + step + available.length) % available.length]);
}

function prepare(photo) {
    if (!photo.naturalWidth) {
        photo.hidden = true;
        const message = document.createElement('span');
        message.textContent = 'Photo unavailable';
        photo.before(message);
        return;
    }
    if (typeof dialog.showModal === 'function') {
        const button = document.createElement('button');
        button.type = 'button';
        button.setAttribute('aria-haspopup', 'dialog');
        button.setAttribute('aria-label', 'View ' + photo.nextElementSibling.textContent);
        button.addEventListener('click', () => show(photo));
        photo.before(button);
        button.append(photo);
    }
}

launch.addEventListener('click', () => show(availablePhotos()[0]));
previous.addEventListener('click', () => advance(-1));
next.addEventListener('click', () => advance(1));
dialog.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault();
        advance(event.key === 'ArrowLeft' ? -1 : 1);
    }
});

// Keep the original caption order even when the photos finish loading out of order.
function photoReady(photo) {
    prepare(photo);
    const count = availablePhotos().length;
    launch.hidden = count === 0 || typeof dialog.showModal !== 'function';
    if (photos.every(image => image.complete) && count === 0) {
        availability.textContent = 'The archived photos are unavailable. The original captions are listed below.';
    }
    if (dialog.open) {
        show(current);
    }
}

for (const photo of photos) {
    if (photo.complete) {
        photoReady(photo);
    } else {
        photo.addEventListener('load', () => photoReady(photo), { once: true });
        photo.addEventListener('error', () => photoReady(photo), { once: true });
    }
}
