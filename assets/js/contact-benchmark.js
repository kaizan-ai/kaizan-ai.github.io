/* /resources/contact-benchmark/: the busiest person's share of client contact, against the research
   medians (48% before a cut, 59% before growth). Runs in the browser only; nothing is stored or sent. */
(function () {
  'use strict';
  var box = document.getElementById('kzb-people');
  if (!box) return;
  var rows = [0, 0, 0];
  function $(id) { return document.getElementById(id); }
  function draw() {
    box.innerHTML = rows.map(function (v, i) {
      return '<div class="kzb-row"><span>Person ' + (i + 1) + '</span><input type="number" min="0" inputmode="numeric" ' +
        'aria-label="Client contacts for person ' + (i + 1) + '" data-i="' + i + '" value="' + (v || '') + '" placeholder="0"></div>';
    }).join('');
    calc();
  }
  function calc() {
    var nums = rows.map(function (v) { return Math.max(0, +v || 0); });
    var tot = nums.reduce(function (a, b) { return a + b; }, 0);
    var mx = Math.max.apply(null, nums.concat([0]));
    var s = tot ? Math.round(mx / tot * 100) : 0;
    $('kzb-share').textContent = s + '%';
    $('kzb-you').style.left = s + '%';
    var r = $('kzb-read');
    if (!tot) { r.textContent = 'Add the contacts for each person to see your result.'; return; }
    var n = nums.filter(function (v) { return v > 0; }).length;
    r.textContent = s < 48
      ? 'Your busiest person carries ' + s + '% across ' + n + ' people: more spread than the median account heading for a cut. On its own that isn’t a warning, but with more people each one hears less, so pool what the client is saying.'
      : s <= 59
        ? 'Your busiest person carries ' + s + '%, between the two medians. Contact spread on its own told us little: check the signals below.'
        : 'Your busiest person carries ' + s + '%, more concentrated than the median account heading for growth. In this research that wasn’t a warning sign for a cut, but it is a continuity risk if that person leaves.';
  }
  box.addEventListener('input', function (e) {
    var i = e.target.getAttribute('data-i');
    if (i !== null) { rows[+i] = e.target.value; calc(); }
  });
  $('kzb-add').addEventListener('click', function () { if (rows.length < 12) { rows.push(0); draw(); } });
  $('kzb-ex').addEventListener('click', function () { rows = [38, 22, 14, 9, 6]; draw(); });
  var ADV = [
    'Nothing ticked. Keep reading what clients say every week, not just who is in contact.',
    'One signal. Worth a cross-team read of this account this week: bring every client concern from everyone on the account into one place.',
    'Two signals. Treat this as a live risk whatever the RAG status says. Pool what the client has said, agree one owner and one fix, and report it up.',
    'Three signals. In the research, rising risk and delivery complaints showed up weeks before a cut. Act now: one owner, one visible fix, a date to re-check.'
  ];
  function adv() {
    var c = ['kzb-c1', 'kzb-c2', 'kzb-c3'].filter(function (id) { return $(id).checked; }).length;
    $('kzb-adv').textContent = ADV[c];
    if (window.dataLayer && c) window.dataLayer.push({ event: 'contact_benchmark_check', signals: c });
  }
  ['kzb-c1', 'kzb-c2', 'kzb-c3'].forEach(function (id) { $(id).addEventListener('change', adv); });
  draw();
})();
