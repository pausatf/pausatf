(function () {
    'use strict';

    function attachToggle(containerSelector, label) {
        var container = document.querySelector(containerSelector);
        if (!container) {
            return;
        }
        var nav = container.querySelector('ul.nav');
        if (!nav) {
            return;
        }

        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'pausatf-mobile-toggle';
        btn.setAttribute('aria-expanded', 'false');
        btn.textContent = '\u2630 ' + label;

        btn.addEventListener('click', function () {
            var isOpen = nav.classList.toggle('is-open');
            btn.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        });

        nav.parentNode.insertBefore(btn, nav);
    }

    document.addEventListener('DOMContentLoaded', function () {
        attachToggle('#p-menu-content', 'Menu');
        // The page menu above is hidden on phones, so this bar is the site's whole navigation.
        attachToggle('#cat-nav-content', 'Menu');
    });
})();
