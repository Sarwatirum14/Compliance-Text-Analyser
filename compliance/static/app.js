const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
const RANK = { high: 0, medium: 1, low: 2 };
let report = null, tab = 'risks';

const say = (msg) => { $('status').textContent = msg; };
async function api(path, options) {
  const r = await fetch(path, options).catch(() => { throw new Error('Could not reach the server. Please try again.'); });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Something went wrong. Please try again.');
  return body;
}

async function analyse(request) {
  $('go').disabled = true;
  say($('engine').value === 'llm' ? 'The model is reading the document…' : 'Reading…');
  try { report = await request(); tab = 'risks'; show(); say(''); } catch (e) { say(e.message); } finally { $('go').disabled = false; }
}
const analyseText = () => analyse(() => api('api/analyse', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: $('text').value, engine: $('engine').value }) }));
const analyseFile = (file) => { const f = new FormData(); f.append('file', file); return analyse(() => api(`api/analyse-file?engine=${$('engine').value}`, { method: 'POST', body: f })); };

function marking(on) {
  $('form').hidden = on; for (const id of ['sheet', 'notes', 'edit', 'export']) $(id).hidden = !on;
  document.querySelector('main').classList.toggle('marked', on);
}
function show() {
  marking(true);
  $('text').value = report.text;
  $('score').textContent = report.risk_score;
  const n = report.risks.length, high = report.risks.filter((r) => r.severity === 'high').length;
  $('verdict').textContent = n ? `out of 100. ${n} clause${n > 1 ? 's' : ''} to check${high ? `, ${high} serious` : ''}.` : 'out of 100. No risky wording found.';
  $('meta').textContent = `${report.engine === 'rules' ? 'Rules engine' : `Model: ${report.engine.slice(4)}`}. ` +
    (report.rejected_quotes ? `${report.rejected_quotes} finding(s) removed because the quote is not in the document.` : 'Every quote was matched to the document.');
  render();
}
function render() {
  for (const b of document.querySelectorAll('[data-tab]')) {
    const k = b.dataset.tab; b.textContent = `${{ risks: 'Risks', dates: 'Dates', entities: 'Names & amounts' }[k]} ${report[k].length}`;
    b.setAttribute('aria-pressed', k === tab);
  }
  const items = report[tab].map((x, i) => ({ ...x, i }));
  // Document: overlapping quotes are skipped in the sheet but stay in the list.
  const sheet = $('sheet'); sheet.replaceChildren(); let at = 0;
  for (const x of items) {
    if (x.start < at) continue;
    sheet.append(report.text.slice(at, x.start));
    const m = el('mark', x.severity || tab, report.text.slice(x.start, x.end));
    m.dataset.i = x.i; m.onclick = () => focus(x.i, 'list'); sheet.append(m); at = x.end;
  }
  sheet.append(report.text.slice(at));
  if (tab === 'risks') items.sort((a, b) => RANK[a.severity] - RANK[b.severity] || a.start - b.start);
  $('list').replaceChildren(...items.map((x) => {
    const b = el('button'); b.dataset.i = x.i; b.onclick = () => focus(x.i, 'sheet');
    if (tab === 'risks') b.append(el('span', `sev ${x.severity}`, { high: 'Serious', medium: 'Check', low: 'Minor' }[x.severity]), el('b', '', x.category), el('q', '', x.quote), el('small', '', x.why));
    else if (tab === 'dates') b.append(el('b', '', x.meaning), el('q', '', x.quote), el('small', '', x.iso || 'Day and month are unclear. Please confirm.'));
    else b.append(el('b', '', x.quote), el('small', '', { organisation: 'Organisation', person: 'Person', money: 'Amount', email: 'Email', law: 'Law or standard' }[x.type]));
    const li = el('li'); li.append(b); return li;
  }));
  if (!items.length) $('list').append(el('li', '', 'Nothing found here.'));
}
function focus(i, scroll) {
  document.querySelectorAll('.on').forEach((n) => n.classList.remove('on'));
  for (const where of ['sheet', 'list']) { const n = $(where).querySelector(`[data-i="${i}"]`); if (n) { n.classList.add('on'); if (where === scroll) n.scrollIntoView({ block: 'center' }); } }
}

$('form').onsubmit = (e) => { e.preventDefault(); $('text').value.trim() ? analyseText() : say('Paste some text or choose a file first.'); };
$('pick').onclick = () => $('file').click();
$('file').onchange = (e) => { if (e.target.files[0]) analyseFile(e.target.files[0]); e.target.value = ''; };
$('edit').onclick = () => { marking(false); $('text').focus(); };
$('engine').onchange = () => report && !$('sheet').hidden && analyseText();
$('export').onclick = () => { const { text, ...r } = report; const a = el('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(r, null, 2)], { type: 'application/json' })); a.download = 'compliance-report.json'; a.click(); URL.revokeObjectURL(a.href); };
document.querySelectorAll('[data-tab]').forEach((b) => { b.onclick = () => { tab = b.dataset.tab; render(); }; });
const desk = $('desk');
for (const t of ['dragover', 'dragleave', 'drop']) desk.addEventListener(t, (e) => { e.preventDefault(); desk.classList.toggle('drag', t === 'dragover'); if (t === 'drop' && e.dataTransfer.files[0]) analyseFile(e.dataTransfer.files[0]); });

async function loadSample(name) { try { $('text').value = (await api(`api/samples/${encodeURIComponent(name)}`)).text; await analyseText(); } catch (e) { say(e.message); } }
$('sample').onchange = (e) => e.target.value && loadSample(e.target.value);
try {
  const info = await api('api/info');
  $('sample').append(new Option('Choose…', ''), ...info.samples.map((s) => new Option(s.replace(/_/g, ' ').replace('.txt', ''), s)));
  if (info.llm) { $('engine').append(new Option(`AI model (${info.model})`, 'llm')); }
  const first = info.samples.find((s) => s.startsWith('vendor')); if (first) { $('sample').value = first; await loadSample(first); }
} catch (e) { say(e.message); }
