// Link each archived page to the archive index and find a name in its results.
(() => {
    if (!document.body || document.querySelector('.archive-bar, .pausatf-archive-bar')) return;

    const bar = document.createElement('div');
    bar.className = 'archive-bar';
    bar.setAttribute('role', 'search');
    bar.setAttribute('aria-label', 'This page');

    const home = document.createElement('a');
    home.href = '/data/';
    home.textContent = '← PAUSATF Archive';

    const input = document.createElement('input');
    input.type = 'search';
    input.placeholder = 'Find athlete or club...';
    input.setAttribute('aria-label', 'Find on this page');

    const status = document.createElement('span');
    status.setAttribute('role', 'status');

    bar.append(home, input, status);
    document.body.prepend(bar);

    input.addEventListener('input', () => { status.textContent = ''; });
    input.addEventListener('keydown', event => {
        if (event.key !== 'Enter') return;
        event.preventDefault();
        const query = input.value.trim();
        status.textContent = query && !find(query, event.shiftKey) ? 'Not found' : '';
    });

    function find(query, backwards) {
        // The browser also matches the text typed in the search box. Step past it once.
        for (let attempt = 0; attempt < 2; attempt++) {
            if (!window.find(query, false, backwards, true)) return false;
            if (!bar.contains(getSelection().anchorNode)) return true;
        }
        return false;
    }
})();
