// Replays recorded runs. Nothing here calls a model: every model output shown was recorded on a Mac
// and saved in data.json by src/build_site_data.py. The browser only recomputes figures from the 135 published rows.
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const el = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'class') e.className = v; else if (k === 'text') e.textContent = v; else e.setAttribute(k, v);
    }
    kids.flat().forEach((k) => k != null && e.append(k.nodeType ? k : document.createTextNode(String(k))));
    return e;
  };
  const pct = (v) => (100 * v).toFixed(1) + '%';
  const title = (s) => s.toLowerCase().replace(/(^|[\s-])\S/g, (m) => m.toUpperCase());
  const DIVS = { '1': [0], '2': [1], '3': [2], '4': [3], 'U': [4], 'X': [5], '1-4': [0, 1, 2, 3] };

  let D = null, paths = {};

  // ---------- film: armed only when film.mp4 exists; until then the provisional poster stays, without a button
  function film() {
    const btn = $('.film-poster'); const hero = $('.film-hero');
    if (!btn) return;
    hero.classList.add('film-pending');
    btn.setAttribute('aria-disabled', 'true'); btn.tabIndex = -1;
    const src = btn.dataset.filmPending;
    fetch(src, { method: 'HEAD' }).then((r) => {
      if (!r.ok || !(r.headers.get('content-type') || '').startsWith('video')) return;
      const v = document.createElement('video'); v.preload = 'metadata'; v.muted = true; v.src = src;
      v.addEventListener('loadedmetadata', () => {
        const s = Math.round(v.duration); const len = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
        $('.len', btn).textContent = len;
        btn.setAttribute('aria-label', `Play the film, ${len}, with voice and English subtitles`);
        v.removeAttribute('src'); v.load();
      });
      const img = $('img', btn);
      const poster = btn.dataset.filmPoster;
      const probe = new Image();
      probe.onload = () => { img.src = poster; };
      probe.src = poster;
      fetch(btn.dataset.filmVtt, { method: 'HEAD' }).then((t) => { if (!t.ok) delete btn.dataset.filmVtt; }).catch(() => { delete btn.dataset.filmVtt; }).finally(() => {
        btn.dataset.filmSrc = src;
        btn.removeAttribute('aria-disabled'); btn.tabIndex = 0;
        hero.classList.remove('film-pending');
        $('.film-watch', btn).hidden = false;
        const s = document.createElement('script'); s.src = 'film-grand.js'; document.body.append(s);
      });
    }).catch(() => {});
  }

  // ---------- map
  function drawMap(map) {
    const svg = $('#map');
    svg.setAttribute('viewBox', `0 0 ${map.width} ${map.height}`);
    const ns = 'http://www.w3.org/2000/svg';
    map.districts.forEach((d) => {
      const p = document.createElementNS(ns, 'path');
      p.setAttribute('d', d.d); p.setAttribute('fill-rule', 'evenodd');
      const t = document.createElementNS(ns, 'title'); t.textContent = `${title(d.district)}, ${d.region} region`;
      p.append(t); svg.append(p); paths[d.district] = p;
    });
    (map.regions || []).forEach((r) => {
      const p = document.createElementNS(ns, 'path');
      p.setAttribute('d', r.d); p.setAttribute('class', 'region-line'); p.setAttribute('fill', 'none');
      svg.append(p);
    });
    const g = {};
    map.districts.forEach((d) => { (g[d.region] = g[d.region] || []).push(d); });
    const nudge = { Central: [-40, 40], Eastern: [30, 60], Northern: [0, -10], Western: [-10, 20] };
    Object.entries(g).forEach(([name, ds]) => {
      const t = document.createElementNS(ns, 'text');
      const [dx, dy] = nudge[name] || [0, 0];
      t.setAttribute('x', ds.reduce((a, d) => a + d.cx, 0) / ds.length + dx);
      t.setAttribute('y', ds.reduce((a, d) => a + d.cy, 0) / ds.length + dy);
      t.setAttribute('class', 'region-name'); t.textContent = name; svg.append(t);
    });
  }
  function light(names, edited = []) {
    const on = new Set(names), ed = new Set(edited);
    Object.entries(paths).forEach(([n, p]) => { p.classList.toggle('on', on.has(n)); p.classList.toggle('edit', ed.has(n)); });
    $('#map-legend').textContent = names.length ? `${names.length} district${names.length > 1 ? 's' : ''} named in the answer` : 'No district in this answer';
  }

  // ---------- browser recompute, from the published counts (a check, not a model run)
  function share(rows, div) {
    let n = 0, d = 0;
    rows.forEach((r) => { DIVS[div].forEach((i) => { n += r.div[i]; }); d += div === 'X' ? r.cand : r.sat; });
    return d ? n / d : null;
  }
  function recompute(plan, counts) {
    const rows = Object.entries(counts).map(([k, v]) => ({ name: k, ...v }));
    const m = plan.metric || {};
    if (m.measure !== 'share' || (m.sex && m.sex !== 'all')) return null;
    if (plan.intent === 'vs_national') {
      const nat = share(rows, m.division), sp = plan.vs_national || {};
      const pool = sp.within ? rows.filter((r) => r.r === title(sp.within)) : rows;
      const list = pool.map((r) => [r.name, share([r], m.division)]).filter(([, v]) => (sp.direction === 'below' ? v < nat : v > nat)).sort((a, b) => a[1] - b[1]);
      return { names: list.map((x) => x[0]), values: list.map((x) => x[1]), nat };
    }
    if (plan.intent === 'rank') {
      const sp = plan.rank || {}; const lvl = sp.level || 'district';
      let items;
      if (lvl === 'region') {
        const g = {}; rows.forEach((r) => { (g[r.r] = g[r.r] || []).push(r); });
        items = Object.entries(g).map(([k, rs]) => [k, share(rs, m.division)]);
      } else {
        const pool = sp.within ? rows.filter((r) => r.r === title(sp.within)) : rows;
        items = pool.map((r) => [r.name, share([r], m.division)]);
      }
      items.sort((a, b) => (sp.order === 'lowest' ? a[1] - b[1] : b[1] - a[1]));
      items = items.slice(0, sp.n || 1);
      return { names: items.map((x) => x[0]), values: items.map((x) => x[1]) };
    }
    return null;
  }

  // ---------- the slip
  const slip = () => $('#slip');
  function fields(run, extra = []) {
    const dl = el('dl', { class: 'fields' });
    const add = (k, v) => { if (v) dl.append(el('dt', { text: k }), el('dd', { text: v })); };
    add('Measure', run.definition);
    add('Period', run.period);
    add('Source', run.source);
    extra.forEach(([k, v]) => add(k, v));
    add('Run', run.run_line);
    return dl;
  }
  function trace(run) {
    const box = el('div', { class: 'trace' });
    box.append(el('p', {}, el('span', { class: 'who', text: 'The model returned, in full ' }), '(it picks a query and its settings, never a number):'));
    box.append(el('pre', { text: run.raw.trim() }));
    if (run.sql_run && run.sql_run.length) {
      box.append(el('p', {}, el('span', { class: 'who', text: 'The code then ran ' }), '(read-only, built from the validated settings):'));
      run.sql_run.forEach((s) => box.append(el('pre', { text: s.sql + (s.params.length ? `\n-- parameters: ${JSON.stringify(s.params)}` : '') })));
    }
    return el('details', {}, el('summary', { text: 'How the answer was reached' }), box);
  }
  function check(run, withEdit) {
    const r = recompute(run.plan, D.counts);
    if (!r) return null;
    const same = r.names.length === run.names.length && r.names.every((n, i) => n === run.names[i]) && r.values.every((v, i) => Math.abs(v - run.values[i]) < 1e-9);
    const box = el('div', { class: 'check trace' });
    box.append(el('p', { class: 'check-line' }, el('b', { text: same ? 'Same result. ' : 'Different result. ' }),
      `Recomputed just now in your browser from the 135 published rows: ${r.names.length} ${r.names.length === 1 ? 'entry' : 'entries'}, ${same ? 'identical names and figures' : 'see the repository'}. This is a check by plain arithmetic, not a model run.`));
    if (withEdit && run.plan.intent === 'vs_national') {
      const btn = el('button', { type: 'button', class: 'edit-btn', text: 'Try a synthetic edit of the counts' });
      const note = el('p', { class: 'edit-note' });
      let edited = false;
      btn.addEventListener('click', () => {
        if (edited) { edited = false; light(run.names); btn.textContent = 'Try a synthetic edit of the counts'; note.textContent = ''; return; }
        const last = run.names[run.names.length - 1];
        const copy = JSON.parse(JSON.stringify(D.counts));
        const div = run.plan.metric.division;
        let k = 0, res = r;
        while (res.names.includes(last) && k < 2000) {
          k += 5; copy[last] = JSON.parse(JSON.stringify(D.counts[last]));
          if (div === '1-4') { copy[last].div[3] += k; copy[last].div[4] -= k; } else { copy[last].div[DIVS[div][0]] += k; copy[last].div[4] -= k; }
          res = recompute(run.plan, copy);
        }
        edited = true; light(res.names, [last]);
        btn.textContent = 'Undo the edit';
        note.textContent = `Synthetic test, on a copy in your browser: ${k} ${title(last)} candidates moved from Division U to Division ${div === '1-4' ? '4' : div}. The same plan, run again on the edited counts, now gives ${res.names.length} districts; ${title(last)} (in ochre on the map) leaves the list. The model was not called again and nothing was retrained.`;
      });
      box.append(btn, note);
    }
    return el('details', {}, el('summary', { text: 'Check it in your browser' }), box);
  }
  function answered(run, opts = {}) {
    const s = slip(); s.replaceChildren();
    s.append(el('div', { class: 'slip-top' }, el('span', {}, el('b', { text: 'Result slip' }), ' from PLE 2020 district counts'), el('span', { text: opts.tag || 'Answered' })));
    if (opts.follows) s.append(el('p', { class: 'slip-follow', text: `Follow-up to “${opts.follows}”` }));
    s.append(el('p', { class: 'slip-q', text: run.q }));
    s.append(el('div', { class: 'figure-row' }, el('span', { class: 'big', text: run.big }), el('span', { class: 'big-l', text: run.big_label })));
    if (run.names.length) {
      const ul = el('ul', { class: 'names', 'aria-label': 'Answer' });
      run.names.forEach((n, i) => ul.append(el('li', {}, title(n), el('span', { text: run.value_kind === 'share' ? pct(run.values[i]) : String(run.values[i]) }))));
      s.append(ul);
    }
    s.append(fields(run, run.pages_line ? [] : []));
    s.append(trace(run));
    const c = check(run, opts.edit); if (c) s.append(c);
    const reg = run.level === 'region' ? (run.names_light || run.names)[0] : null;
    light(reg ? D.region_districts[reg] || [] : run.names);
    if (reg) $('#map-legend').textContent = `${reg} region: ${(D.region_districts[reg] || []).length} districts`;
  }
  function clarify(run) {
    const s = slip(); s.replaceChildren();
    s.append(el('div', { class: 'slip-top' }, el('span', {}, el('b', { text: 'Result slip' }), ' from PLE 2020 district counts'), el('span', { text: 'Asked back' })));
    s.append(el('p', { class: 'slip-q', text: run.q }));
    s.append(el('p', { class: 'ask-back', text: 'Which do you mean?' }));
    s.append(el('p', { class: 'why', text: run.text }));
    const opts = el('div', { class: 'opts' });
    run.options.forEach((o) => {
      const b = el('button', { type: 'button', class: 'opt', text: o.q });
      b.addEventListener('click', () => answered(o, { follows: run.q, tag: 'Answered after asking back' }));
      opts.append(b);
    });
    s.append(opts);
    s.append(fields({ ...run, definition: null }));
    s.append(trace(run));
    light([]);
  }
  function limit(run) {
    const s = slip(); s.replaceChildren();
    s.append(el('div', { class: 'slip-top' }, el('span', {}, el('b', { text: 'Result slip' }), ' from PLE 2020 district counts'), el('span', { text: 'No figure given' })));
    s.append(el('p', { class: 'slip-q', text: run.q }));
    s.append(el('span', { class: 'stamp', text: 'Not in the data' }));
    s.append(el('p', { class: 'why', text: run.text }));
    const alt = el('button', { type: 'button', class: 'alt', text: `What the table can say instead: “${run.alternative.q}”` });
    alt.addEventListener('click', () => answered(run.alternative, { follows: run.q, tag: 'A scenario threshold, not a target' }));
    s.append(el('div', { class: 'opts' }, alt));
    s.append(fields({ ...run, definition: null }));
    s.append(trace(run));
    light([]);
  }
  function showCase(key) {
    document.querySelectorAll('.case').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.case === key)));
    const run = D.cases[key];
    if (key === 'answer') answered(run, { edit: true }); else if (key === 'clarify') clarify(run); else limit(run);
  }

  // ---------- register
  function register() {
    const reg = $('#register');
    const qs = D.order.map((id) => D.questions[id]);
    const phone = window.matchMedia('(max-width: 760px)').matches;
    // desktop: one column per question, a thin spacer column between categories; phone: 18 per line, no spacers
    const tpl = phone ? 'repeat(18, minmax(0, 1fr))'
      : D.cat_spans.map(([, n]) => `repeat(${n}, minmax(0, 1fr))`).join(' 6px ');
    const cats = el('div', { class: 'reg-cats', 'aria-hidden': 'true' });
    const strip = el('div', { class: 'cat-strip' });
    strip.style.gridTemplateColumns = tpl;
    let col = 1;
    D.cat_spans.forEach(([label, n], k) => {
      const sp = el('span', { text: n >= 3 ? label : '', title: label });
      sp.style.gridColumn = `${col} / span ${n}`; strip.append(sp); col += n + 1;
    });
    cats.append(strip);
    if (!phone) reg.append(cats);
    const starts = new Set(D.gaps);
    D.runs.forEach((run) => {
      const row = el('div', { class: 'reg-row' });
      row.append(el('div', { class: 'run-l' }, run.label, el('small', { text: run.sub })));
      const cells = el('div', { class: 'cells', role: 'group', 'aria-label': `${run.label}, ${run.sub}: one mark per question` });
      cells.style.gridTemplateColumns = tpl;
      qs.forEach((q, k) => {
        if (!phone && starts.has(k)) cells.append(el('span', { class: 'spacer', 'aria-hidden': 'true' }));
        const o = run.cells[q.id];
        const c = el('button', { type: 'button', class: `cell ${o}`, 'aria-pressed': 'false', 'aria-label': `Question ${q.id}: ${q.q} ${D.outcome_words[o]}` });
        c.addEventListener('click', () => detail(run, q, c));
        cells.append(c);
      });
      row.append(cells);
      const a = run.counts.all;
      row.append(el('div', { class: 'run-score' }, el('b', { text: `${a.wrong} of ${a.given}` }), 'answers given were wrong'));
      reg.append(row);
    });
  }
  function detail(run, q, cell) {
    document.querySelectorAll('.cell[aria-pressed="true"]').forEach((c) => c.setAttribute('aria-pressed', 'false'));
    cell.setAttribute('aria-pressed', 'true');
    const d = D.details[run.key][q.id];
    const box = $('#detail'); box.hidden = false; box.replaceChildren();
    box.append(el('h4', { text: `${q.id}. ${q.q}` }));
    box.append(el('p', { class: 'cat-of', text: D.cat_names[q.cat] }));
    box.append(el('p', {}, el('b', { text: 'Expected: ' }), q.expected, q.split === 'heldout' ? ' (held-out question)' : ''));
    box.append(el('p', {}, el('b', { text: `${run.label}, ${run.sub}: ` }), D.outcome_words[run.cells[q.id]] + '. ', d.shown));
    box.append(el('details', {}, el('summary', { text: 'Raw model output' }), el('pre', { text: d.raw })));
  }

  // ---------- tally
  function tally() {
    const t = $('#tally');
    const head = el('thead', {}, el('tr', {}, el('th', { scope: 'col', text: 'Run' }), el('th', { scope: 'col', text: 'Wrong answers / answers given' }),
      el('th', { scope: 'col', text: 'Answerable questions resolved' }), el('th', { scope: 'col', text: 'Answerable but declined or failed' }),
      el('th', { scope: 'col', text: 'Rightly asked back or declined' })));
    const body = el('tbody');
    D.runs.forEach((run) => {
      const a = run.counts.all, h = run.counts.heldout;
      body.append(el('tr', {}, el('th', { scope: 'row' }, run.label, el('small', { text: run.sub })),
        el('td', { class: 'lead', 'data-l': 'Wrong answers / answers given' }, `${a.wrong} / ${a.given}`, el('small', { text: `held out: ${h.wrong} / ${h.given}` }), el('small', { text: `${run.counts.split.on_answerable} on answerable questions, ${run.counts.split.where_none_due} where no figure was due` })),
        el('td', { 'data-l': 'Answerable questions resolved' }, `${a.resolved} / ${a.answerable}`, el('small', { text: `held out: ${h.resolved} / ${h.answerable}` })),
        el('td', { 'data-l': 'Answerable but declined or failed' }, `${a.wrongly_declined + a.failed} / ${a.answerable}`, el('small', { text: `asked back or refused ${a.wrongly_declined}, failed ${a.failed}` })),
        el('td', { 'data-l': 'Rightly asked back or declined' }, `${a.abstain_ok} / ${a.abstain_expected}`, el('small', { text: `held out: ${h.abstain_ok} / ${h.abstain_expected}` }))));
    });
    t.append(head, body);
  }

  // ---------- memory bars
  function bars() {
    const box = $('#bars'); const MAX = 18;
    const at = (g) => `${(100 * g / MAX).toFixed(2)}%`;
    D.memory.forEach((m) => {
      const bar = el('div', { class: 'bar', role: 'img', 'aria-label': `${m.name}: weights ${m.weights_gib} GiB, cache ${m.kv_cache_gib} GiB${m.linear_state_gib ? `, recurrent state ${m.linear_state_gib} GiB` : ''}, total ${m.total_gib} GiB of 16` });
      let x = 0;
      const seg = (cls, g, label) => { const s = el('span', { class: `seg ${cls}`, text: label }); s.style.left = at(x); s.style.width = at(Math.min(g, MAX - x)); x += g; bar.append(s); };
      seg('seg-w', m.weights_gib, `weights ${m.weights_gib}`);
      seg('seg-kv', m.kv_cache_gib, `cache ${m.kv_cache_gib}`);
      if (m.linear_state_gib) seg('seg-st', m.linear_state_gib, `${m.linear_state_gib}`);
      const line16 = el('span', { class: 'line', title: '16 GiB' }); line16.style.left = at(16); bar.append(line16);
      const line90 = el('span', { class: 'line', title: 'vLLM default, 90% of the card' }); line90.style.left = at(14.4); line90.style.opacity = '0.45'; bar.append(line90);
      if (m.total_gib > 16) { const over = el('span', { class: 'seg seg-over', text: '' }); over.style.left = at(16); over.style.width = at(Math.min(m.total_gib, MAX) - 16); bar.append(over); }
      const verdict = el('div', { class: `verdict${m.fits_vllm_default_09 ? '' : ' over'}` }, el('b', { text: `${m.total_gib} GiB` }), m.fits_vllm_default_09 ? 'fits, with room left' : 'does not fit');
      box.append(el('div', { class: 'bar-row' }, el('div', { class: 'bar-l' }, m.name, el('small', { text: m.note })), bar, verdict));
    });
    const ticks = el('div', { class: 'ticks' });
    [0, 4, 8, 12, 16].forEach((g) => { const s = el('span', { text: `${g} GiB` }); s.style.left = at(g); ticks.append(s); });
    box.append(el('div', { class: 'scale' }, el('span'), ticks, el('span')));
    box.append(el('p', { class: 'bar-note', text: 'Dashed lines: the 16 GiB card, and 14.4 GiB, the share vLLM takes by default (90%). The third model was not benched; it shows where a common 8-billion model lands in the same scenario: over the card unless its cache is compressed or conversations are shorter.' }));
  }

  function decide() {
    const dl = $('#decide');
    D.decision.forEach(([k, v]) => dl.append(el('dt', { text: k }), el('dd', { text: v })));
  }

  function fill() {
    document.querySelectorAll('[data-k]').forEach((n) => { const v = D.k[n.dataset.k]; if (v != null) n.textContent = v; });
  }

  film();
  Promise.all([fetch('data.json').then((r) => r.json()), fetch('map.json').then((r) => r.json())]).then(([data, map]) => {
    D = data; fill(); drawMap(map);
    document.querySelectorAll('.case').forEach((b) => b.addEventListener('click', () => showCase(b.dataset.case)));
    $('.cases').addEventListener('keydown', (e) => {
      if (!['ArrowDown', 'ArrowUp', 'ArrowLeft', 'ArrowRight'].includes(e.key)) return;
      const tabs = [...document.querySelectorAll('.case')]; const i = tabs.indexOf(document.activeElement); if (i < 0) return;
      const n = tabs[(i + (e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
      n.focus(); showCase(n.dataset.case); e.preventDefault();
    });
    showCase('answer'); register(); tally(); bars(); decide();
  });
})();
