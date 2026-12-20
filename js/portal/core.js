// Shared data layer (Flask + SQLite API) and the portal's common UI.
// The API client, auth state, validation and error handling are unchanged;
// only the markup produced by the helpers below follows the landing design system.
const $ = s => document.querySelector(s);
const e = v => String(v ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const peso = n => '₱' + Number(n).toLocaleString('en-PH');
const later = d => new Date(Date.now() + d * 864e5).toISOString().slice(0, 10);

// ---- API client -----------------------------------------------------------
let CSRF = '';
async function api(method, url, body) {
  const opt = { method, headers: {}, credentials: 'same-origin' };
  if (body !== undefined) {
    opt.headers['Content-Type'] = 'application/json';
    opt.body = JSON.stringify(body);
  }
  // CSRF protects every state change (POST/PUT/DELETE), including body-less
  // DELETEs -- Flask-WTF rejects those without the header.
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) opt.headers['X-CSRFToken'] = CSRF;
  const r = await fetch(url, opt);
  let data = null;
  try { data = await r.json(); } catch {}
  if (!r.ok) {
    const msg = data?.error?.message || `Request failed (${r.status}).`;
    const err = new Error(msg);
    err.status = r.status;
    err.code = data?.error?.code;
    err.fields = data?.error?.fields;
    throw err;
  }
  return data;
}
async function ensureCsrf() {
  if (CSRF) return CSRF;
  const d = await api('GET', '/api/csrf-token');
  CSRF = d.csrf_token;
  return CSRF;
}
// Loading + error helpers so every view can show feedback.
const loading = (msg = 'Loading…') => `<div class="state" role="status"><img src="assets/icons/star-blue.png" alt="">${e(msg)}</div>`;
const errorState = msg => `<div class="state err" role="alert">${e(msg || 'Something went wrong.')}</div>`;

// ---- Auth state -----------------------------------------------------------
let me = null;        // { id, name, email, phone, role } or null
let meRole = 'customer';

async function bootAuth() {
  try {
    const d = await api('GET', '/api/me');
    me = d.user; meRole = me?.role || 'customer';
  } catch { me = null; }
  await ensureCsrf();
}

// ---- Domain caches + loaders ---------------------------------------------
// Package/departure lookups by id, matching the shapes the serializers return.
let _packages = [], _pkgMap = new Map();
async function loadPackages() {
  const d = await api('GET', '/api/packages?active=0');  // include inactive for director
  _packages = d.packages || [];
  _pkgMap = new Map(_packages.map(p => [p.id, p]));
  return _packages;
}
const pkg = id => _pkgMap.get(id) || { id, name: 'Removed package', stops: '', img: '', price: 0, days: 0, desc: '' };

// ---- Presentation helpers (landing design system) ------------------------
const BRAND = 'Seven Winds Travel & Tours';
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
// Server dates are UTC ISO strings: "2027-01-09" (departure) or "2026-12-19 08:15:00" (stamps).
const utc = s => new Date(String(s).length > 10 ? String(s).replace(' ', 'T') + 'Z' : String(s) + 'T00:00:00Z');
const dateFmt = s => { const d = utc(s); return Number.isNaN(d) ? String(s ?? '') : `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}, ${d.getUTCFullYear()}`; };
const dayFmt = s => { const d = utc(s); return Number.isNaN(d) ? String(s ?? '') : `${WEEKDAYS[d.getUTCDay()]}, ${dateFmt(s)}`; };
const stampFmt = s => { const d = utc(s); return Number.isNaN(d) ? String(s ?? '') : `${dateFmt(s)}, ${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')} UTC`; };
// The number stays with its noun ("1 traveler") and with each time unit ("22h"), so a wrap never orphans "traveler" or splits "22h 38m".
const plural = (n, word) => `${n}\u00a0${word}${+n === 1 ? '' : 's'}`;
const first = s => String(s || '').trim().split(/\s+/)[0] || 'traveler';
const initials = s => (String(s || '').trim().split(/\s+/).slice(0, 2).map(w => w[0]).join('') || 'SW').toUpperCase();
const wrap = html => `<div class="wrap">${html}</div>`;
const setTitle = t => { document.title = t ? `${t} · ${BRAND}` : BRAND; };

const notice = text => modal('Notice', `<p>${text}</p>`, () => {}, 'OK', { cancel: false });
// Status chips. Booking status is filled; payment status is outlined (.pay) when shown beside it.
const badge = (s, cls = '') => `<span class="s ${s}${cls ? ' ' + cls : ''}">${s}</span>`;
const payBadge = s => badge(s, 'pay');
const chips = b => `${badge(b.status)}${payBadge(b.paid)}`;
// Time left before a deadline. tight = non-breaking spaces: cards keep the whole
// "2d 22h 38m left" on one line, table cells may wrap between the units.
const left = (date, tight = false) => {
  const m = Math.floor((new Date(date.replace(' ', 'T') + 'Z') - Date.now()) / 6e4);
  if (m < 0) return 'Deadline passed';
  const sp = tight ? '\u00a0' : ' ';
  return `${Math.floor(m / 1440)}d${sp}${Math.floor(m / 60) % 24}h${sp}${m % 60}m${sp}left`;
};
setInterval(() => document.querySelectorAll('[data-due]').forEach(x => {
  x.textContent = left(x.dataset.due, !x.closest('td'));
  x.classList.toggle('Failed', x.textContent === 'Deadline passed');
}), 30000);
// Deadline chip for a booking: the countdown while payment is open, "Closed" once paid or cancelled.
const due = b => {
  if (b.paid === 'Paid' || b.status === 'Cancelled') return badge('Closed', 'Inactive');
  return `<span class="s Unpaid" data-due="${e(b.due)}">${left(b.due)}</span>`;
};
// table(): rows are arrays of strings or { html, cls, value } cells (value = sort key,
// cls = 'num' / 'act' / 'cell-full').  Returns '' when there are no rows, so the
// caller can show a contextual empty state.
const num = html => ({ html, cls: 'num' });
const table = (heads, rows, nosort = false) => rows.length
  ? `<div class="table-wrap"><table><thead><tr>${heads.map((h, i) => `<th${nosort || !h ? ' class="nosort"' : ''}>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr data-row>${r.map((c, i) => {
    const o = typeof c === 'object' ? c : { html: c };
    return `<td${o.cls ? ` class="${o.cls}"` : ''}${o.value !== undefined ? ` data-value="${e(o.value)}"` : ''}${heads[i] ? ` data-label="${e(heads[i])}"` : ''}>${o.html}</td>`;
  }).join('')}</tr>`).join('')}</tbody></table></div>`
  : '';
const emptyState = (title, text = '', action = '') => `<div class="empty"><img src="assets/icons/flower-plum.png" alt=""><b>${title}</b>${text ? `<span>${text}</span>` : ''}${action}</div>`;
const tools = (statuses = [], ph = 'Search this list') => `<div class="tools noprint"><label class="f-field"><span>Search</span><input type="search" data-q placeholder="${e(ph)}" aria-label="Search"></label>${statuses.length ? `<label class="f-field select"><span>Status</span><select data-q aria-label="Filter by status"><option value="">All statuses</option>${statuses.map(s => `<option>${s}</option>`).join('')}</select></label>` : ''}</div>`;
const act = (a, id, label, cls = 'btn-line') => `<button type="button" class="btn btn-sm ${cls}" data-a="${a}" data-id="${e(id)}">${label}</button>`;
const noMatch = text => `<p class="no-match" data-filter-empty hidden>${text}</p>`;

// fields: [name, label, type, value, placeholder, hint] — a hint sits in the label row, password fields get a Show/Hide toggle.
// valid() and the server-error handler look up the .err span via closest('label'),
// so the extra .ctl wrapper around the input stays transparent to them.
const fields = list => list.map(([n, l, t = 'text', v = '', ph = '', hint = '']) => {
  const ac = { email: 'email', tel: 'tel', name: 'name' }[n] || '';
  return `<label class="fld"><span class="lbl">${l}${hint ? `<span class="lbl-hint">${e(hint)}</span>` : ''}</span><span class="ctl"><input name="${n}" type="${t}" value="${e(v)}" placeholder="${e(ph)}" ${ac ? `autocomplete="${ac}"` : ''} required ${t === 'password' ? 'minlength="8" autocomplete="new-password"' : ''} ${t === 'number' ? 'min="0"' : ''} ${t === 'tel' ? 'pattern="^\\+639\\d{9}$"' : ''}>${t === 'password' ? '<button type="button" class="peek" data-peek aria-label="Show password" aria-pressed="false"><img src="assets/icons/show-pw.svg" alt=""></button>' : ''}</span><span class="err"></span></label>`;
}).join('');
// Password show/hide is delegated, so views and modals never re-wire it.
document.addEventListener('click', ev => {
  const pk = ev.target.closest('[data-peek]');
  if (!pk) return;
  const inp = pk.closest('.ctl').querySelector('input');
  const show = inp.type === 'password';
  inp.type = show ? 'text' : 'password';
  pk.setAttribute('aria-pressed', String(show));
  pk.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
  pk.querySelector('img').src = `assets/icons/${show ? 'hide' : 'show'}-pw.svg`;
});
function valid(form) {
  let ok = true;
  form.querySelectorAll('input[name]').forEach(i => {
    i.setCustomValidity(i.type !== 'password' && i.required && !i.value.trim() ? 'This field is required.' : i.name === 'phone' && !/^\+639\d{9}$/.test(i.value) ? 'Use +639XXXXXXXXX.' : i.name === 'confirm' && i.value !== form.elements.password.value ? 'Passwords do not match.' : '');
    const msg = i.validationMessage;
    if (msg) i.setAttribute('aria-invalid', 'true'); else i.setAttribute('aria-invalid', 'false');
    const out = i.closest('label')?.querySelector('.err');
    if (out) out.textContent = msg;
    ok = i.checkValidity() && ok;
  });
  return ok;
}
// Writes a server field error under its input (same lookup as valid()).
function fieldError(field, msg) {
  if (!field) return;
  field.setCustomValidity(typeof msg === 'string' ? msg : '');
  if (msg) field.setAttribute('aria-invalid', 'true');
  const out = field.closest('label')?.querySelector('.err');
  if (out) out.textContent = msg;
}
// modal/onOk is async-aware; pass an async fn and it awaits before close.
function modal(title, body, onOk, okText = 'Save', { cancel = true } = {}) {
  const d = document.createElement('dialog');
  d.innerHTML = `<form novalidate><button type="button" class="modal-close" data-close aria-label="Close">Close</button><h2><img src="assets/icons/star-white.png" alt="">${title}</h2><div class="modal-body">${body}</div><p class="modal-actions"><button class="btn btn-gold">${okText}</button>${cancel ? '<button type="button" class="btn btn-ghost" data-close>Cancel</button>' : ''}</p></form>`;
  document.body.append(d); d.showModal();
  d.onclose = () => d.remove();
  d.addEventListener('click', ev => { if (ev.target.closest('[data-close]')) d.close(); });
  const btn = d.querySelector('.modal-actions button');
  btn.disabled = false;
  d.querySelector('form').onsubmit = async ev => {
    ev.preventDefault();
    if (!valid(ev.target)) return;
    btn.disabled = true; btn.textContent = 'Please wait…';
    try {
      await onOk(Object.fromEntries(new FormData(ev.target)));
      d.close(); render();
    } catch (err) {
      notice(err.message || 'Could not save.');
    } finally {
      btn.disabled = false; btn.textContent = okText;
    }
  };
}
const confirmBox = (text, fn, okText = 'Yes, continue') => modal('Please confirm', `<p>${text}</p>`, fn, okText);

// Edit/add a passenger. Talks to the API; the server adjusts qty + slots.
async function editPassenger(p, bid) {
  modal(p ? 'Edit passenger' : 'Add passenger', fields([['name', 'Full name', 'text', p?.name], ['birth', 'Birth date', 'date', p?.birth]]),
    async v => {
      if (p) {
        await api('PUT', `/api/passengers/${p.id}`, { name: v.name, birth: v.birth });
        return;
      }
      await api('POST', `/api/bookings/${bid}/passengers`, { name: v.name, birth: v.birth });
    });
}
// Director updates a booking's status/payment. Server handles slot accounting.
function setStatusModal(b) {
  modal('Update ' + b.id, ['status', 'paid'].map(k => `<label class="fld"><span class="lbl">${k === 'paid' ? 'Payment' : 'Booking status'}</span><select name="${k}">${(k === 'paid' ? ['Unpaid', 'Paid'] : ['Pending', 'Confirmed', 'Cancelled']).map(s => `<option ${s === (k === 'paid' ? b.paid : b.status) ? 'selected' : ''}>${s}</option>`).join('')}</select></label>`).join(''),
    async v => {
      const body = {};
      if (v.status && v.status !== b.status) body.status = v.status;
      if (v.paid && v.paid !== b.paid) body.payment = v.paid;
      if (Object.keys(body).length) await api('PUT', `/api/bookings/${b.id}`, body);
    });
}

// Invoice body. The printable invoice shows the demo payment notice and
// (when paid) the payment reference and date. Director and owner both use it.
async function invoiceBody(b) {
  let pays = [];
  try { pays = (await api('GET', `/api/bookings/${b.id}/payments`)).payments || []; } catch {}
  const successPay = pays.find(p => p.result === 'Success');
  const pax = (await api('GET', `/api/bookings/${b.id}/passengers`)).passengers || [];
  const p = pkg(b.pkg), total = b.price * b.qty;
  const payLine = successPay
    ? `Paid via ${e(successPay.method)} on ${stampFmt(successPay.created_at)}. Reference ${e(successPay.reference)}.`
    : (b.paid === 'Paid' ? 'Marked as paid.' : '');
  const payBtn = (b.paid !== 'Paid' && b.status !== 'Cancelled' && b.user === me?.email)
    ? '<button type="button" class="btn btn-gold" data-a="pay" data-id="' + e(b.id) + '">Pay now</button>' : '';
  const open = b.paid !== 'Paid' && b.status !== 'Cancelled';
  const remove = (b.user === me?.email || meRole === 'director') && open;
  return `<article class="invoice">
  <header class="inv-head">
    <div class="inv-brand"><img src="assets/icons/logo.png" alt=""><span><b>Seven Winds</b><span>Travel &amp; Tours · Teyvat Travel Services</span></span></div>
    <div class="inv-no"><span class="inv-kicker">Invoice</span><p class="inv-title">${e(b.id)}</p><div class="inv-status">${chips(b)}</div></div>
  </header>
  <dl class="inv-meta">
    <div><dt>Tour package</dt><dd>${e(p.name)}</dd></div>
    <div><dt>Departure</dt><dd>${dayFmt(b.date)}</dd></div>
    <div><dt>Travelers</dt><dd>${b.qty}</dd></div>
    <div class="wide"><dt>Booked for</dt><dd>${e(b.user)}</dd></div>
  </dl>
  <div class="table-card">${table(['Item', 'Quantity', 'Unit price', 'Amount'], [[{ html: 'Tour fare' }, num(b.qty), num(peso(b.price)), num(peso(total))]], true)}</div>
  <p class="inv-total"><span>Total</span><b>${peso(total)}</b></p>
  <h2 class="inv-sec"><img src="assets/icons/coins-purple.png" alt="">Payment</h2>
  ${open ? `<p class="pay-line"><span class="countdown">Payment window closes in <b data-due="${e(b.due)}">${left(b.due, true)}</b></span> <span>by ${stampFmt(b.due)}.</span></p>` : ''}
  ${payLine ? `<p class="pay-line">${payLine}</p>` : ''}
  <p class="demo-note"><img src="assets/icons/sparkle-purple.png" alt=""><span><strong>Demo payment. No real charge.</strong> Payments on this site are simulated.</span></p>
  <h2 class="inv-sec"><img src="assets/icons/focus-purple.png" alt="">Passengers</h2>
  ${table(['Name', 'Birth date', ''], pax.map(x => [{ html: `<b>${e(x.name)}</b>` }, dateFmt(x.birth), { html: `<span class="noprint">${act('pedit', x.id, 'Edit')}${remove ? act('pdel', x.id, 'Remove', 'btn-line danger') : ''}</span>`, cls: 'act' }])) || '<p class="pay-line">No passenger records on this booking.</p>'}
  <div class="inv-actions noprint">${payBtn}<button type="button" class="btn btn-line" data-a="print">Print invoice</button><a class="btn btn-line" href="#bookings">Back to bookings</a></div>
</article>`;
}

// ---- Sort + filter delegation (unchanged behaviour, applied to [data-row] rows) ----
function applyFilters() {
  const ctrls = [...document.querySelectorAll('[data-q], [data-max]')];
  const q = [...document.querySelectorAll('[data-q]')].map(i => i.value.toLowerCase());
  const firstCtl = document.querySelector('[data-q]');
  let shown = 0, total = 0;
  document.querySelectorAll('[data-row]').forEach(r => {
    if (firstCtl && !(firstCtl.compareDocumentPosition(r) & Node.DOCUMENT_POSITION_FOLLOWING)) return;
    total++;
    const max = +document.querySelector('[data-max]')?.value || Infinity;
    r.hidden = +r.dataset.price > max || !q.every(x => r.textContent.toLowerCase().includes(x));
    if (!r.hidden) shown++;
  });
  // Result count pill + "no results" notice next to the filtered list (as on the landing page).
  const status = document.querySelector('[data-filter-status]');
  if (status) {
    const noun = status.dataset.filterStatus || 'entries';
    const active = ctrls.some(c => c.value);
    status.textContent = shown === 0 ? `No ${noun} found.` : active ? `${shown} ${shown === 1 ? noun.replace(/s$/, '') : noun} found.` : `Showing all ${total} ${noun}.`;
    status.hidden = false;
  }
  document.querySelectorAll('[data-filter-empty]').forEach(el => { el.hidden = shown > 0; });
}
document.addEventListener('input', ev => {
  if (ev.target.matches('[data-q], [data-max]')) applyFilters();
});
document.addEventListener('click', async ev => {
  if (ev.target.closest('[data-clear]')) {
    document.querySelectorAll('[data-q], [data-max]').forEach(c => { c.value = ''; });
    applyFilters();
    return;
  }
  const th = ev.target.closest('th');
  if (th) {
    const tbl = th.closest('table'), body = tbl.tBodies[0], i = th.cellIndex, dir = th.dataset.dir === '1' ? -1 : 1;
    th.dataset.dir = dir;
    tbl.querySelectorAll('th').forEach(h => h.removeAttribute('aria-sort'));
    th.setAttribute('aria-sort', dir === 1 ? 'ascending' : 'descending');
    const val = c => c.dataset.value ?? c.textContent;
    body.append(...[...body.rows].sort((a, b) => dir * val(a.cells[i]).localeCompare(val(b.cells[i]), undefined, { numeric: true })));
  }
  const t = ev.target.closest('[data-a]');
  if (!t) return;
  const { a, id } = t.dataset;
  ev.preventDefault();
  try {
    if (a === 'print') { print(); return; }
    if (a === 'pay') { location.hash = `pay/${e(id)}`; return; }
    if (a === 'dates') { document.getElementById('dates')?.scrollIntoView({ behavior: 'smooth', block: 'start' }); return; }
    if (a === 'pedit') {
      // Fetch the passenger row, then open the edit modal.
      const p = await findPassenger(id);
      if (p) editPassenger(p);
      return;
    }
    if (a === 'padd') { editPassenger(null, id); return; }
    if (a === 'pdel') {
      const p = await findPassenger(id);
      if (!p) return;
      confirmBox(`Remove ${e(p.name)} from this booking?`, async () => {
        await api('DELETE', `/api/passengers/${p.id}`);
      }, 'Remove');
      return;
    }
    if (actions[a]) await actions[a](id);
  } catch (err) { notice(err.message); }
});

// Helper: find a passenger row by id across the current user's bookings.
async function findPassenger(paxId) {
  try {
    const list = (await api('GET', '/api/bookings')).bookings || [];
    for (const b of list) {
      const pax = (await api('GET', `/api/bookings/${b.id}/passengers`)).passengers || [];
      const hit = pax.find(p => String(p.id) === String(paxId));
      if (hit) return hit;
    }
  } catch {}
  return null;
}

// ---- Shell: header nav, mobile menu, skip link, back to top --------------
// Logged out: the landing nav (Nations dropdown included); "Sign in" is the portal's own gate.
const NATIONS = [['Mondstadt', 'mondstadt'], ['Liyue', 'liyue'], ['Inazuma', 'inazuma'], ['Sumeru', 'sumeru'], ['Fontaine', 'fontaine'], ['Natlan', 'natlan'], ['Snezhnaya', 'snezhnaya']];
const guestNav = page => `<a href="index.html">Home</a><div class="has-menu"><button type="button" class="disc" aria-expanded="false" aria-haspopup="true">Nations</button><ul class="menu">${NATIONS.map(([n, f]) => `<li><a href="nations/${f}.html">${n}</a></li>`).join('')}</ul></div><a href="index.html#about">Company Profile</a><a href="index.html#faq">FAQ</a><a href="index.html#contact">Contact</a><a href="#login"${page === 'login' ? ' aria-current="page"' : ''}>Sign in</a>`;
// Logged in: [route, label, extra routes that also count as current] + public site + log out.
const siteNav = (items, page) => items.map(([n, label, also]) => `<a href="#${n}"${(also ? also.includes(page) : n === page) ? ' aria-current="page"' : ''}>${label}</a>`).join('') + `<a href="index.html">Public site</a><button type="button" class="out" data-a="logout">Log out</button>`;
// Result-count pill above a filtered list; applyFilters() fills it in ("Showing all N …").
const statusPill = noun => `<p class="filter-empty" role="status" aria-live="polite" data-filter-status="${noun}" hidden></p>`;
function renderNav(html) {
  $('#portal-nav').innerHTML = html;
  closeMenu();
}
function closeMenu() {
  const header = $('.site-header');
  if (!header.classList.contains('is-open') && !header.querySelector('.is-open')) return;
  header.classList.remove('is-open');
  header.querySelectorAll('.is-open').forEach(x => x.classList.remove('is-open'));
  $('.menu-toggle').setAttribute('aria-expanded', 'false');
}
(function wireShell() {
  const header = $('.site-header'), btn = $('.menu-toggle');
  btn.addEventListener('click', () => {
    const open = header.classList.toggle('is-open');
    btn.setAttribute('aria-expanded', String(open));
  });
  document.addEventListener('click', ev => {
    if (!header.contains(ev.target)) closeMenu();
    const disc = ev.target.closest('.nav .disc');
    if (disc) {
      const open = disc.parentElement.classList.toggle('is-open');
      disc.setAttribute('aria-expanded', String(open));
    }
    if (ev.target.closest('#portal-nav a, #portal-nav .out, #portal-nav [data-a]')) closeMenu();
  });
  document.addEventListener('keydown', ev => {
    if (ev.key === 'Escape' && header.classList.contains('is-open')) { closeMenu(); btn.focus(); }
  });
  addEventListener('resize', () => { if (innerWidth > 800) closeMenu(); });
  // These anchors must not touch the hash, which the portals use for routing.
  $('.skip-link').addEventListener('click', ev => { ev.preventDefault(); $('#view').focus(); scrollTo(0, 0); });
  $('.to-top').addEventListener('click', ev => { ev.preventDefault(); scrollTo({ top: 0, behavior: 'smooth' }); });
  // A package image whose path is broken hides instead of showing the browser's broken icon.
  document.addEventListener('error', ev => { if (ev.target.tagName === 'IMG') ev.target.classList.add('broken'); }, true);
})();
