/**
 * Atelier — Light / Dark theme switch
 *
 * Loaded in <head> so the saved theme is applied before the first paint
 * (no flash of the wrong theme). The switch itself is mounted into the page
 * chrome once the DOM is ready:
 *   - landing page  -> inside .nav-lusion-links
 *   - auth pages    -> inside .landing-nav-links
 *   - app pages     -> floating in the top-right corner
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'atelier-theme';
  var root = document.documentElement;

  function getStored() {
    try { return localStorage.getItem(STORAGE_KEY); } catch (e) { return null; }
  }

  function store(theme) {
    try { localStorage.setItem(STORAGE_KEY, theme); } catch (e) { /* private mode */ }
  }

  function apply(theme) {
    if (theme !== 'light' && theme !== 'dark') theme = 'dark';
    root.setAttribute('data-theme', theme);

    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', theme === 'light' ? '#F7F5F0' : '#05050A');
  }

  // Resolve the initial theme. The product is dark-first, so "dark" is the
  // default; an explicit choice is remembered across pages. A `?theme=`
  // query param (handy for sharing or testing) wins for the current load.
  var initial = getStored();
  try {
    var param = new URLSearchParams(window.location.search).get('theme');
    if (param === 'light' || param === 'dark') initial = param;
  } catch (e) { /* very old browsers */ }
  apply(initial === 'light' ? 'light' : 'dark');

  function sync(btn) {
    var light = root.getAttribute('data-theme') === 'light';
    btn.setAttribute('aria-checked', light ? 'true' : 'false');
    btn.classList.toggle('is-light', light);
    btn.title = light ? 'Switch to dark theme' : 'Switch to light theme';
  }

  function createToggle() {
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'theme-toggle';
    btn.setAttribute('role', 'switch');
    btn.setAttribute('aria-label', 'Toggle light and dark theme');
    btn.innerHTML =
      '<span class="theme-toggle-track">' +
        '<i class="fas fa-sun theme-toggle-icon theme-toggle-sun" aria-hidden="true"></i>' +
        '<i class="fas fa-moon theme-toggle-icon theme-toggle-moon" aria-hidden="true"></i>' +
        '<span class="theme-toggle-thumb" aria-hidden="true"></span>' +
      '</span>';

    btn.addEventListener('click', function () {
      var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
      apply(next);
      store(next);
      sync(btn);
      document.dispatchEvent(new CustomEvent('themechange', { detail: { theme: next } }));
    });

    sync(btn);
    return btn;
  }

  function mount() {
    if (document.querySelector('.theme-toggle')) return;

    var btn = createToggle();
    var landingNav = document.querySelector('.nav-lusion-links');
    var authNav = document.querySelector('.landing-nav-links');

    if (landingNav) {
      var pill = landingNav.querySelector('.nav-pill');
      if (pill) landingNav.insertBefore(btn, pill);
      else landingNav.appendChild(btn);
    } else if (authNav) {
      authNav.appendChild(btn);
    } else {
      btn.classList.add('theme-toggle-float');
      document.body.appendChild(btn);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mount);
  } else {
    mount();
  }

  // Small public API for other page scripts.
  window.AtelierTheme = {
    get: function () { return root.getAttribute('data-theme'); },
    set: function (theme) {
      apply(theme);
      store(theme);
      var btn = document.querySelector('.theme-toggle');
      if (btn) sync(btn);
    },
    toggle: function () {
      window.AtelierTheme.set(root.getAttribute('data-theme') === 'light' ? 'dark' : 'light');
    }
  };
})();
