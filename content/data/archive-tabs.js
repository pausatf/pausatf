const tabList = document.querySelector('#demo .archive-links');
const tabs = [...tabList.querySelectorAll('a')];
const panels = tabs.map(tab => document.getElementById(tab.hash.slice(1)));

function selectTab(selected) {
    for (const [index, tab] of tabs.entries()) {
        const active = tab === selected;
        tab.setAttribute('aria-selected', String(active));
        tab.tabIndex = active ? 0 : -1;
        panels[index].hidden = !active;
    }
}

tabList.setAttribute('role', 'tablist');
for (const [index, tab] of tabs.entries()) {
    const panel = panels[index];
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', panel.id);
    panel.setAttribute('role', 'tabpanel');
    panel.setAttribute('aria-labelledby', tab.id);
    panel.tabIndex = 0;

    function loadPhotos() {
        for (const image of panel.querySelectorAll('img')) image.loading = 'eager';
    }

    tab.addEventListener('mouseenter', loadPhotos);
    tab.addEventListener('focus', loadPhotos);
    tab.addEventListener('click', event => {
        event.preventDefault();
        selectTab(tab);
        tab.focus();
    });
    tab.addEventListener('keydown', event => {
        const targets = {
            ArrowLeft: (index + tabs.length - 1) % tabs.length,
            ArrowRight: (index + 1) % tabs.length,
            Home: 0,
            End: tabs.length - 1,
            ' ': index,
        };
        if (!Object.hasOwn(targets, event.key)) return;
        event.preventDefault();
        const target = tabs[targets[event.key]];
        selectTab(target);
        target.focus();
    });
}
selectTab(tabs.find(tab => tab.hash === location.hash) ?? tabs[0]);
