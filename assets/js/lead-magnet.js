/* Gated lead-magnet cards in blog posts (markup: tools/blog.py lead_magnet_html).
   Each .lm-card carries its own asset in data attributes (data-lm-url, -title, -key, -post, -page).
   Posts to the same HubSpot form as the white-paper strip, then opens the asset in the tab opened at
   submit time and shows an inline thank-you. No redirect, and a separate localStorage key, so the
   white-paper pop-up (kz-wp-popup) is not affected. */
(function () {
  'use strict';
  var PORTAL = '144688314', GUID = 'bae37d8b-ce80-453b-8a02-6a378decb06e';
  var FREE = ['gmail.com','googlemail.com','yahoo.com','yahoo.co.uk','hotmail.com','hotmail.co.uk',
    'outlook.com','live.com','msn.com','aol.com','icloud.com','me.com','mac.com','proton.me',
    'protonmail.com','gmx.com','gmx.de','mail.com','yandex.com','zoho.com','fastmail.com',
    'tutanota.com','duck.com','hey.com'];

  // UTM attribution: same sessionStorage store and keys as wp-strip.js / trial-form.js / book-call.js.
  var UTM_STORE = 'kz-utm';
  var UTM_ALL = ['utm_source', 'utm_medium', 'utm_term', 'qr_placement', 'utm_cta', 'utm_campaign', 'utm_content',
    'utm_country', 'utm_usp', 'utm_angle', 'utm_hook', 'gclid', 'utm_id', 'utm_adgroup'];
  function getUtmValues() {
    var saved = {};
    try { saved = JSON.parse(sessionStorage.getItem(UTM_STORE) || '{}') || {}; } catch (e) {}
    var params = new URLSearchParams(window.location.search);
    var fromUrl = UTM_ALL.some(function (k) { return params.has(k); });
    var replaceSet = UTM_ALL.some(function (k) { return k !== 'gclid' && params.has(k); });
    if (fromUrl) {
      UTM_ALL.forEach(function (k) {
        if (replaceSet) saved[k] = (params.get(k) || '').slice(0, 255);
        else if (params.has(k)) saved[k] = params.get(k).slice(0, 255);
      });
      try { sessionStorage.setItem(UTM_STORE, JSON.stringify(saved)); } catch (e) {}
    }
    return saved;
  }
  getUtmValues();

  function emailError(v) {
    if (!v) return 'Please enter your work email.';
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)) return 'That doesn’t look like a valid email.';
    if (FREE.indexOf(v.split('@')[1].toLowerCase()) !== -1) return 'Please use your work email, not a personal address.';
    return null;
  }
  function setErr(field, msg) {
    field.classList.toggle('has-error', !!msg);
    field.querySelector('.lm-err').textContent = msg || '';
  }

  document.querySelectorAll('.lm-card').forEach(function (card) {
    var form = card.querySelector('.lm-form');
    if (!form) return;
    var email = form.querySelector('input[type="email"]');
    var role = form.querySelector('select');
    var eField = email.closest('.lm-field'), rField = role.closest('.lm-field');
    var btn = form.querySelector('button[type="submit"]');
    var fail = form.querySelector('.lm-fail');
    var thanks = card.querySelector('.lm-thanks');
    var url = card.getAttribute('data-lm-url');
    email.addEventListener('input', function () { setErr(eField, null); });
    role.addEventListener('change', function () { setErr(rField, null); });

    form.addEventListener('submit', function (e) {
      e.preventDefault();
      fail.classList.remove('is-visible');
      var eErr = emailError(email.value.trim());
      var rErr = role.value ? null : 'Please select your job title.';
      setErr(eField, eErr); setErr(rField, rErr);
      if (eErr || rErr) { (eErr ? email : role).focus(); return; }
      if (btn.disabled) return;
      var label = btn.innerHTML;
      btn.disabled = true; btn.innerHTML = 'Submitting…';
      // Open the asset tab now (still the user's click) so popup blockers allow it.
      var tab = window.open('', '_blank');

      var fields = [
        { objectTypeId: '0-1', name: 'email', value: email.value.trim() },
        { objectTypeId: '0-1', name: 'jobtitle', value: role.value }
      ];
      var utm = getUtmValues();
      ['utm_source','utm_medium','utm_campaign','utm_content','utm_term'].forEach(function (k) {
        if (utm[k]) fields.push({ objectTypeId: '0-1', name: k, value: utm[k] });
      });
      fetch('https://api.hsforms.com/submissions/v3/integration/submit/' + PORTAL + '/' + GUID, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          fields: fields,
          // The asset name rides in pageName ("<post> | <asset>") until the form has an asset property.
          context: { pageUri: window.location.href, pageName: card.getAttribute('data-lm-page'),
                     hutk: (document.cookie.match(/hubspotutk=([^;]+)/) || [])[1] }
        })
      }).then(function (res) {
        if (!res.ok) throw new Error('HubSpot ' + res.status);
        window.dataLayer = window.dataLayer || [];
        window.dataLayer.push({ event: 'lead_magnet_download', asset: card.getAttribute('data-lm-key'), post: card.getAttribute('data-lm-post') });
        try { localStorage.setItem('kz-lm-' + card.getAttribute('data-lm-post') + '-' + card.getAttribute('data-lm-key'), String(Date.now())); } catch (er) {}
        if (tab) tab.location.href = url;
        form.hidden = true;
        thanks.hidden = false;
        thanks.setAttribute('tabindex', '-1');
        thanks.focus();
      }).catch(function () {
        if (tab) tab.close();
        fail.classList.add('is-visible');
        btn.disabled = false; btn.innerHTML = label;
      });
    });
  });
})();
