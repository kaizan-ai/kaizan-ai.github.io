/* Blog posts: step and timeline sequences (.kz-flow, built by tools/blog.py).
   Each step fades in as it scrolls into view and the rail fills in gold as the
   reader moves down it. CSS does the motion; this only toggles classes and sets
   --kz-flow-fill. Without JS, or with reduced motion, everything is simply shown. */
(function () {
  'use strict';
  var flows = document.querySelectorAll('[data-flow]');
  if (!flows.length || !('IntersectionObserver' in window)) return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.documentElement.classList.add('js-kz-flow');

  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); }
    });
  }, { threshold: 0.15, rootMargin: '0px 0px -12% 0px' });
  Array.prototype.forEach.call(flows, function (f) {
    Array.prototype.forEach.call(f.querySelectorAll('.kz-flow-item'), function (it) { io.observe(it); });
  });

  // Rail fill: how far the reading line (60% down the viewport) has travelled through each flow.
  var ticking = false;
  function fill() {
    ticking = false;
    var line = window.innerHeight * 0.6;
    Array.prototype.forEach.call(flows, function (f) {
      var r = f.getBoundingClientRect();
      var p = r.height ? (line - r.top) / r.height : 0;
      f.style.setProperty('--kz-flow-fill', Math.max(0, Math.min(1, p)).toFixed(3));
    });
  }
  window.addEventListener('scroll', function () {
    if (!ticking) { ticking = true; window.requestAnimationFrame(fill); }
  }, { passive: true });
  window.addEventListener('resize', fill);
  fill();
})();

/* Revealed lists ([data-reveal], on `bands: true` posts): each item slides in as it
   scrolls into view. Without JS, or with reduced motion, everything is simply shown. */
(function () {
  'use strict';
  var items = document.querySelectorAll('[data-reveal] > li');
  if (!items.length || !('IntersectionObserver' in window)) return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.documentElement.classList.add('js-kz-reveal');
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); }
    });
  }, { threshold: 0.2, rootMargin: '0px 0px -15% 0px' });
  Array.prototype.forEach.call(items, function (it) { io.observe(it); });
})();

/* Prediction rails ([data-rail], on `bands: true` posts): the line from one prediction's
   bubble to the next fills in gold as the reader moves down. Without JS it is simply full. */
(function () {
  'use strict';
  var rails = document.querySelectorAll('[data-rail]');
  if (!rails.length || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.documentElement.classList.add('js-kz-rail');
  var tags = document.querySelectorAll('.kz-pred-tag');
  var ticking = false;
  function fill() {
    ticking = false;
    var line = window.innerHeight * 0.6;
    // Each prediction's dot pops as the reading line reaches it.
    Array.prototype.forEach.call(tags, function (t) {
      if (t.getBoundingClientRect().top < line) t.classList.add('is-in');
    });
    Array.prototype.forEach.call(rails, function (r) {
      var b = r.getBoundingClientRect();
      var p = b.height ? (line - b.top) / b.height : 0;
      r.style.setProperty('--kz-rail-fill', Math.max(0, Math.min(1, p)).toFixed(3));
    });
  }
  window.addEventListener('scroll', function () {
    if (!ticking) { ticking = true; window.requestAnimationFrame(fill); }
  }, { passive: true });
  window.addEventListener('resize', fill);
  fill();
})();

/* Films with sound (.kz-film, built by tools/blog.py): a big play button over the
   poster starts the film with sound; after that the normal video controls take over. */
(function () {
  'use strict';
  document.querySelectorAll('.kz-film').forEach(function (fig) {
    var v = fig.querySelector('video'), btn = fig.querySelector('.kz-film-play');
    if (!v || !btn) return;
    fig.classList.add('js-kz-film');
    btn.addEventListener('click', function () {
      v.muted = false;
      var p = v.play();
      if (p && p.catch) p.catch(function () {});
    });
    v.addEventListener('play', function () { fig.classList.add('is-playing'); });
    v.addEventListener('ended', function () { fig.classList.remove('is-playing'); });
  });
})();
