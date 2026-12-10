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
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  function light(names, edited = []) {
    const on = new Set(names), ed = new Set(edited);
    Object.entries(paths).forEach(([n, p]) => { p.classList.toggle('on', on.has(n)); p.classList.toggle('edit', ed.has(n)); });
    const leg = $('#map-legend'); leg.replaceChildren(names.length ? `${plural(names.length, 'district', 'districts')} named in the answer` : 'No district in this answer');
    if (edited.length) leg.append(el('span', { class: 'key key-edit', 'aria-hidden': 'true' }), ` ${edited.map(title).join(', ')}: counts edited, a synthetic test`);
  }

  // ---------- browser recompute, from the published counts (a check, not a model run)
  function share(rows, div) {
    let n = 0, d = 0;
    rows.forEach((r) => { DIVS[div].forEach((i) => { n += r.div[i]; }); d += div === 'X' ? r.cand : r.sat; });
    return d ? n / d : null; // no denominator: undefined, never 0
  }
  // ties broken by name, as an ORDER BY with a second key would
  const byValue = (asc) => (a, b) => (asc ? a[1] - b[1] : b[1] - a[1]) || a[0].localeCompare(b[0]);
  function recompute(plan, counts) {
    const rows = Object.entries(counts).map(([k, v]) => ({ name: k, ...v }));
    const m = plan.metric || {};
    if (m.measure !== 'share' || (m.sex && m.sex !== 'all')) return null;
    const scope = (sp) => { const w = sp.within && typeof sp.within === 'object' ? sp.within.name : sp.within; return w ? title(String(w)) : null; };
    if (plan.intent === 'vs_national') {
      const nat = share(rows, m.division), sp = plan.vs_national || {}, w = scope(sp);
      if (nat == null) return null;
      const pool = w ? rows.filter((r) => r.r === w) : rows;
      const list = pool.map((r) => [r.name, share([r], m.division)]).filter(([, v]) => v != null && (sp.direction === 'below' ? v < nat : v > nat)).sort(byValue(true));
      return { names: list.map((x) => x[0]), values: list.map((x) => x[1]), nat };
    }
    if (plan.intent === 'rank') {
      const sp = plan.rank || {}; const lvl = sp.level || 'district'; const w = scope(sp);
      let items;
      if (lvl === 'region') {
        const g = {}; rows.forEach((r) => { (g[r.r] = g[r.r] || []).push(r); });
        items = Object.entries(g).map(([k, rs]) => [k, share(rs, m.division)]);
      } else {
        const pool = w ? rows.filter((r) => r.r === w) : rows;
        items = pool.map((r) => [r.name, share([r], m.division)]);
      }
      items = items.filter(([, v]) => v != null).sort(byValue(sp.order === 'lowest')).slice(0, sp.n || 1);
      return { names: items.map((x) => x[0]), values: items.map((x) => x[1]) };
    }
    return null;
  }

  // a synthetic edit for the "below the national figure" case: move candidates of the last district listed from
  // Division U into the division measured, on a copy, until it leaves the list. Returns null when no such edit exists.
  function syntheticEdit(run) {
    const sp = run.plan.vs_national || {}, div = (run.plan.metric || {}).division;
    if (run.plan.intent !== 'vs_national' || sp.direction !== 'below' || !['1', '2', '3', '4', '1-4'].includes(div)) return null;
    const last = run.names[run.names.length - 1];
    const to = div === '1-4' ? 3 : DIVS[div][0];
    const avail = D.counts[last].div[4];
    for (let k = 5; k <= avail; k += 5) {
      const copy = { ...D.counts, [last]: { ...D.counts[last], div: [...D.counts[last].div] } };
      copy[last].div[to] += k; copy[last].div[4] -= k;
      const res = recompute(run.plan, copy);
      if (res && !res.names.includes(last)) return { k, last, to, res };
    }
    return null;
  }

  // ---------- the slip
  const slip = () => $('#slip');
  function sourceDd(src) {
    const dd = el('dd', {}, src.title);
    const link = (n, label) => el('a', { href: `${src.url}#page=${n}`, target: '_blank', rel: 'noopener' }, label || String(n));
    if (src.pages.length) {
      dd.append(src.pages.length > 1 ? ', pages ' : ', page ');
      src.pages.forEach((n, i) => { if (i) dd.append(', '); dd.append(link(n)); });
      if (src.note) dd.append(` (${src.note})`);
    }
    (src.extra || []).forEach(([label, n]) => { dd.append(`${src.pages.length ? ';' : ','} ${label}: page `, link(n)); });
    dd.append(' (', el('a', { href: src.url, target: '_blank', rel: 'noopener' }, 'PDF'), ')');
    return dd;
  }
  function fields(run, extra = []) {
    const dl = el('dl', { class: 'fields' });
    const add = (k, v) => { if (v) dl.append(el('dt', { text: k }), typeof v === 'string' ? el('dd', { text: v }) : v); };
    add('Measure', run.definition);
    add('Denominator', run.denominator);
    add('Period', run.period);
    add('Source', run.source && sourceDd(run.source));
    extra.forEach(([k, v]) => add(k, v));
    return dl;
  }
  function trace(run) {
    const box = el('div', { class: 'trace' });
    box.append(el('p', {}, el('span', { class: 'who', text: 'The model returned, in full' }), ' (it picks a query and its settings, never a number):'));
    box.append(el('pre', { text: run.raw.trim() }));
    if (run.sql_run && run.sql_run.length) {
      box.append(el('p', {}, el('span', { class: 'who', text: 'The code then ran' }), ' (read-only, built from the validated settings):'));
      run.sql_run.forEach((s) => box.append(el('pre', { text: s.sql + (s.params.length ? `\n-- parameters: ${JSON.stringify(s.params)}` : '') })));
    }
    box.append(el('p', { class: 'run-line' }, el('span', { class: 'who', text: 'Run: ' }), run.run_line));
    return el('details', {}, el('summary', { text: 'How the answer was reached' }), box);
  }
  function check(run, opts) {
    const r = recompute(run.plan, D.counts);
    if (!r) return null;
    const same = r.names.length === run.names.length && r.names.every((n, i) => n === run.names[i])
      && r.values.every((v, i) => v != null && run.values[i] != null && Math.abs(v - run.values[i]) < 1e-9);
    const box = el('div', { class: 'check trace' });
    box.append(el('p', { class: 'check-line' }, el('b', { text: opts.synthetic ? 'The recorded answer' : (same ? 'Same result.' : 'Different result.') }),
      `${opts.synthetic ? ', r' : ' R'}ecomputed just now in your browser from the 135 published rows: ${plural(r.names.length, 'entry', 'entries')}, ${same ? 'identical names and figures' : 'see the repository'}. This is a check by plain arithmetic, not a model run.`));
    const ed = opts.edit ? syntheticEdit(run) : null;
    if (ed) {
      const btn = el('button', { type: 'button', class: 'edit-btn', text: opts.synthetic ? 'Undo the edit' : 'Try a synthetic edit of the counts' });
      btn.addEventListener('click', () => {
        if (opts.synthetic) { answered(run, { edit: true, openCheck: true, focusEdit: true }); return; }
        const res = ed.res;
        const edited = { ...run, names: res.names, values: res.values, big: String(res.names.length), big_label: `${run.big_label_head}, ${pct(res.nat)}` };
        answered(edited, { edit: true, synthetic: { ...ed, original: run }, openCheck: true, focusEdit: true });
      });
      box.append(btn);
      if (opts.synthetic) {
        const s = opts.synthetic, o = s.original;
        box.append(el('p', { class: 'edit-note', text: `Synthetic test, on a copy in your browser: ${plural(s.k, 'candidate', 'candidates')} of ${title(s.last)} moved from Division U to Division ${s.to + 1}. The same plan, run again on the edited counts: ${o.names.length} districts before, ${s.res.names.length} after; ${title(s.last)}, in ochre on the map, leaves the list. The model was not called again and nothing was retrained.` }));
      }
    }
    const d = el('details', {}, el('summary', { text: 'Check it in your browser' }), box);
    if (opts.openCheck) d.open = true;
    return d;
  }
  function answered(run, opts = {}) {
    const s = slip(); s.replaceChildren();
    const syn = opts.synthetic;
    s.classList.toggle('synthetic', !!syn);
    s.append(el('div', { class: 'slip-top' }, el('span', {}, el('b', { text: 'Result slip' }), ' from PLE 2020 district counts'), el('span', { text: syn ? 'Synthetic test, not the recorded answer' : (opts.tag || 'Answered') })));
    if (opts.follows) s.append(el('p', { class: 'slip-follow', text: `Follow-up to “${opts.follows}”` }));
    s.append(el('p', { class: 'slip-q', text: run.q }));
    if (syn) s.append(el('p', { class: 'syn-line' }, el('b', { text: `Recorded: ${syn.original.big}` }), ` → after the synthetic edit: ${run.big}`));
    s.append(el('div', { class: 'figure-row' }, el('span', { class: 'big', text: run.big }), el('span', { class: 'big-l', text: run.big_label })));
    if (run.names.length) {
      const ul = el('ul', { class: 'names', 'aria-label': 'Answer' });
      run.names.forEach((n, i) => ul.append(el('li', {}, title(n), ' ', el('span', { text: run.value_kind === 'share' ? pct(run.values[i]) : String(run.values[i]) }))));
      s.append(ul);
    }
    s.append(fields(run));
    s.append(trace(syn ? syn.original : run));
    const c = check(syn ? syn.original : run, opts); if (c) s.append(c);
    const reg = run.level === 'region' ? (run.names_light || run.names)[0] : null;
    light(reg ? D.region_districts[reg] || [] : run.names, syn ? [syn.last] : []);
    if (reg) $('#map-legend').textContent = `${reg} region: ${plural((D.region_districts[reg] || []).length, 'district', 'districts')}`;
    if (opts.focusEdit) { const b = $('.edit-btn', s); if (b) b.focus(); }
  }
  function clarify(run) {
    const s = slip(); s.replaceChildren(); s.classList.remove('synthetic');
    s.append(el('div', { class: 'slip-top' }, el('span', {}, el('b', { text: 'Result slip' }), ' from PLE 2020 district counts'), el('span', { text: 'Asked back' })));
    s.append(el('p', { class: 'slip-q', text: run.q }));
    s.append(el('p', { class: 'ask-back', text: 'The code asks back' }));
    s.append(el('p', { class: 'why', text: run.text }));
    s.append(el('p', { class: 'why-note', text: 'The model returned “clarify”; this question is the code’s fixed text, not the model’s. Its own words are in the trace below.' }));
    const opts = el('div', { class: 'opts' });
    run.options.forEach((o) => {
      const b = el('button', { type: 'button', class: 'opt', text: o.q });
      b.addEventListener('click', () => answered(o, { follows: run.q, tag: 'Answered after asking back' }));
      opts.append(b);
    });
    s.append(opts);
    s.append(fields({ ...run, definition: null, denominator: null }));
    s.append(trace(run));
    light([]);
  }
  function limit(run) {
    const s = slip(); s.replaceChildren(); s.classList.remove('synthetic');
    s.append(el('div', { class: 'slip-top' }, el('span', {}, el('b', { text: 'Result slip' }), ' from PLE 2020 district counts'), el('span', { text: 'No figure given' })));
    s.append(el('p', { class: 'slip-q', text: run.q }));
    s.append(el('span', { class: 'stamp', text: 'Not in the data' }));
    s.append(el('p', { class: 'why', text: run.text }));
    const alt = el('button', { type: 'button', class: 'alt', text: `What the table can say instead: “${run.alternative.q}”` });
    alt.addEventListener('click', () => answered(run.alternative, { follows: run.q, tag: 'A scenario threshold, not a target' }));
    s.append(el('div', { class: 'opts' }, alt));
    s.append(fields({ ...run, definition: null, denominator: null }));
    s.append(trace(run));
    light([]);
  }
  function showCase(key) {
    document.querySelectorAll('.case').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.case === key)));
    $('#slip').setAttribute('aria-labelledby', `tab-${key}`);
    const run = D.cases[key];
    if (key === 'answer') answered(run, { edit: true }); else if (key === 'clarify') clarify(run); else limit(run);
  }

  // ---------- register
  const phoneQ = window.matchMedia('(max-width: 760px)');
  function cell(run, q) {
    const o = run.cells[q.id];
    const c = el('button', { type: 'button', class: `cell ${o}`, 'aria-pressed': 'false', 'aria-label': `Question ${q.id}: ${q.q} ${D.outcome_words[o]}` });
    c.addEventListener('click', () => detail(run, q, c));
    return c;
  }
  function score(run) {
    const a = run.counts.all;
    return el('div', { class: 'run-score' }, el('b', { text: `${a.wrong} of ${a.given}` }), ' answers given were wrong');
  }
  function register() {
    const reg = $('#register'); reg.replaceChildren();
    const qs = D.order.map((id) => D.questions[id]);
    if (phoneQ.matches) {
      // phone: each run in category groups, the category name above its marks
      D.runs.forEach((run) => {
        const row = el('div', { class: 'reg-row reg-phone' });
        row.append(el('div', { class: 'run-l' }, run.label, el('small', { text: run.sub })), score(run));
        const groups = el('div', { class: 'groups', role: 'group', 'aria-label': `${run.label}, ${run.sub}: one mark per question` });
        let k = 0;
        D.cat_spans.forEach(([label, n]) => {
          const g = el('div', { class: 'grp' }, el('span', { class: 'grp-l', text: label, 'aria-hidden': 'true' }));
          const cs = el('div', { class: 'grp-c' });
          qs.slice(k, k + n).forEach((q) => cs.append(cell(run, q)));
          g.append(cs); groups.append(g); k += n;
        });
        row.append(groups); reg.append(row);
      });
      return;
    }
    // desktop: one column per question, a thin spacer column between categories
    const tpl = D.cat_spans.map(([, n]) => `repeat(${n}, minmax(0, 1fr))`).join(' 6px ');
    const strip = el('div', { class: 'cat-strip' });
    strip.style.gridTemplateColumns = tpl;
    let col = 1;
    D.cat_spans.forEach(([label, n]) => {
      const sp = el('span', { text: n >= 3 ? label : '', title: label });
      sp.style.gridColumn = `${col} / span ${n}`; strip.append(sp); col += n + 1;
    });
    reg.append(el('div', { class: 'reg-cats', 'aria-hidden': 'true' }, strip));
    const small = D.cat_spans.filter(([, n]) => n < 3).map(([l]) => l);
    const starts = new Set(D.gaps);
    D.runs.forEach((run) => {
      const row = el('div', { class: 'reg-row' });
      row.append(el('div', { class: 'run-l' }, run.label, el('small', { text: run.sub })));
      const cells = el('div', { class: 'cells', role: 'group', 'aria-label': `${run.label}, ${run.sub}: one mark per question` });
      cells.style.gridTemplateColumns = tpl;
      qs.forEach((q, k) => {
        if (starts.has(k)) cells.append(el('span', { class: 'spacer', 'aria-hidden': 'true' }));
        cells.append(cell(run, q));
      });
      row.append(cells, score(run));
      reg.append(row);
    });
    reg.append(el('p', { class: 'reg-foot' }, `Columns too narrow to name, from left to right after “Sex”: ${small.join(', ')}. Click any mark to read the question, the expected answer and the raw output.`));
  }
  function detail(run, q, cellEl) {
    document.querySelectorAll('.cell[aria-pressed="true"]').forEach((c) => c.setAttribute('aria-pressed', 'false'));
    cellEl.setAttribute('aria-pressed', 'true');
    const d = D.details[run.key][q.id];
    const box = $('#detail'); box.hidden = false; box.replaceChildren();
    box.append(el('h4', { text: `${q.id}. ${q.q}` }));
    box.append(el('p', { class: 'cat-of', text: D.cat_names[q.cat] + (q.split === 'heldout' ? (q.seen ? ' · held out, but read during the smoke test' : ' · held out, never read before the final runs') : '') }));
    box.append(el('p', {}, el('b', { text: 'Expected: ' }), q.expected));
    box.append(el('p', {}, el('b', { text: `${run.label}, ${run.sub}: ` }), `${D.outcome_words[run.cells[q.id]]}. `, d.why ? el('span', { class: 'why-in', text: d.why }) : ''));
    box.append(el('p', { class: 'shown', text: d.shown }));
    if (d.cols) {
      const t = el('table', { class: 'sqlres' });
      t.append(el('thead', {}, el('tr', {}, d.cols.map((c) => el('th', { scope: 'col', text: c })))));
      t.append(el('tbody', {}, d.rows.map((r) => el('tr', {}, r.map((v) => el('td', { text: v == null ? 'NULL' : String(v) }))))));
      box.append(el('div', { class: 'sqlwrap' }, t));
    }
    if (d.before_fix) box.append(el('p', { class: 'fixnote' }, el('b', { text: 'Before the validator fix of 10 December: ' }), d.before_fix, ' The model’s output is the same; the code now reads the region it gave.'));
    box.append(el('details', {}, el('summary', { text: 'Raw model output' }), el('pre', { text: d.raw })));
  }

  // ---------- tally: four outcomes per run, out of 72
  function tally() {
    const t = $('#tally');
    const cols = ['Right answer', 'Wrong figure or name', 'Asked back or declined, fitting reason', 'Failed or unusable', 'Answerable questions resolved'];
    const head = el('thead', {}, el('tr', {}, el('th', { scope: 'col', text: 'Run' }), cols.map((c) => el('th', { scope: 'col', text: c }))));
    const body = el('tbody');
    D.runs.forEach((run) => {
      const a = run.counts.all, h = run.counts.heldout_unseen, f = a.failed_by;
      const fparts = [[f.error, 'error', 'errors'], [f.empty, 'empty result', 'empty results'], [f.declined_answerable, 'answerable declined', 'answerable declined'], [f.reason_does_not_fit, 'reason that does not fit', 'reasons that do not fit']]
        .filter(([n]) => n).map(([n, one, many]) => plural(n, one, many));
      const tr = el('tr', {}, el('th', { scope: 'row' }, run.label, el('small', { text: run.sub })),
        el('td', { class: 'lead', 'data-l': cols[0] }, `${a.correct}`, el('small', { text: `held out, never read: ${h.correct} of ${h.n}` })),
        el('td', { 'data-l': cols[1] }, `${a.wrong}`, el('small', { text: `of ${a.given} answers given; ${a.wrong_where_none_due} where none was due` })),
        el('td', { 'data-l': cols[2] }, `${a.declined}`, el('small', { text: `of ${a.unanswerable} questions the table cannot answer` })),
        el('td', { 'data-l': cols[3] }, `${a.failed}`, el('small', { text: fparts.join(', ') || 'none' })),
        el('td', { 'data-l': cols[4] }, `${a.resolved} / ${a.answerable}`, el('small', { text: `held out, never read: ${h.resolved} / ${h.answerable}` })));
      body.append(tr);
    });
    t.append(head, body);
    const fixed = D.runs.filter((r) => r.changed_by_fix.length);
    const note = $('#fix-note');
    fixed.forEach((r) => {
      const b = r.before_fix;
      note.append(el('p', {}, el('b', { text: `${r.label}, ${r.sub}, before the validator fix: ` }),
        `${b.correct} right, ${b.wrong} wrong, ${b.declined} declined, ${b.failed} failed. It read a region given as an object as an unknown place and refused questions ${r.changed_by_fix.join(', ')}; the recorded model outputs were replayed after the fix, with no new model call.`));
    });
  }

  // ---------- memory bars
  function bars() {
    const box = $('#bars'); const MAX = 18;
    const at = (g) => `${(100 * g / MAX).toFixed(2)}%`;
    const row = (m) => {
      const bar = el('div', { class: 'bar', role: 'img', 'aria-label': `${m.name}: weights ${m.weights_gib} GiB, cache ${m.kv_cache_gib} GiB${m.linear_state_gib ? `, recurrent state ${m.linear_state_gib} GiB` : ''}, total ${m.total_gib} GiB, estimated` });
      let x = 0;
      const seg = (cls, g, label) => { const s = el('span', { class: `seg ${cls}`, text: g >= 1.8 ? label : '' }); s.style.left = at(x); s.style.width = at(Math.min(g, MAX - x)); x += g; bar.append(s); };
      seg('seg-w', m.weights_gib, `weights ${m.weights_gib}`);
      seg('seg-kv', m.kv_cache_gib, `cache ${m.kv_cache_gib}`);
      if (m.linear_state_gib) seg('seg-st', m.linear_state_gib, `state ${m.linear_state_gib}`);
      const line16 = el('span', { class: 'line', title: '16 GiB' }); line16.style.left = at(16); bar.append(line16);
      const line90 = el('span', { class: 'line', title: 'Configured 90% memory budget, 14.4 GiB' }); line90.style.left = at(14.4); line90.style.opacity = '0.45'; bar.append(line90);
      if (m.total_gib > 16) { const over = el('span', { class: 'seg seg-over', text: '' }); over.style.left = at(16); over.style.width = at(Math.min(m.total_gib, MAX) - 16); bar.append(over); }
      const verdict = el('div', { class: `verdict${m.under_90 ? '' : ' over'}` }, el('b', { text: `${m.total_gib} GiB` }),
        m.under_90 ? 'before runtime overhead\u00a0· GPU fit untested' : 'Exceeds this 20 × 4,096-token budget');
      return el('div', { class: 'bar-row' }, el('div', { class: 'bar-l' }, m.name, el('small', { text: m.note })), bar, verdict);
    };
    const scale = () => {
      const ticks = el('div', { class: 'ticks' });
      [0, 4, 8, 12, 16].forEach((g) => { const s = el('span', { class: g === 0 ? 'start' : '', text: `${g} GiB` }); s.style.left = at(g); ticks.append(s); });
      return el('div', { class: 'scale' }, el('span'), ticks, el('span'));
    };
    const benched = D.memory.filter((m) => !/not benched/.test(m.note)), other = D.memory.filter((m) => /not benched/.test(m.note));
    benched.forEach((m) => box.append(row(m)));
    box.append(scale());
    box.append(el('p', { class: 'bar-note', text: 'A card sold as 16 GB can expose about 15 GiB; both benched models stay under 90% of that too in this budget.' }));
    if (other.length) {
      const inner = el('div', { class: 'bars-more' }); other.forEach((m) => inner.append(row(m))); inner.append(scale());
      inner.append(el('p', { class: 'bar-note', text: 'This model was not benched. It shows where a common 8-billion model with full attention in every layer lands in the same scenario: its cache alone takes most of the card, unless the cache is compressed or conversations are shorter.' }));
      box.append(el('details', { class: 'more' }, el('summary', { text: `A third model, for comparison: ${other.map((m) => m.name).join(', ')}` }), inner));
    }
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
    phoneQ.addEventListener('change', () => { register(); $('#detail').hidden = true; });
  });
})();
