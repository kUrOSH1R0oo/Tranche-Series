// Shared data layer (now backed by the Flask + SQLite API) and portal UI.
// localStorage/sessionStorage mock data has been replaced by fetch() calls.
// Routes, search, filters, sorting and the visual design are unchanged.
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
const loading = (msg = 'Loading…') => `<p class="state">${e(msg)}</p>`;
const errorState = msg => `<p class="state err">${e(msg || 'Something went wrong.')}</p>`;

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

const notice = text => modal('Notice', `<p>${text}</p>`, () => {}, 'OK');

const badge = s => `<span class="s ${s}">${s}</span>`;
const left = date => {
  const m = Math.floor((new Date(date.replace(' ', 'T') + 'Z') - Date.now()) / 6e4);
  return m < 0 ? 'Deadline passed' : `${Math.floor(m / 1440)}d ${Math.floor(m / 60) % 24}h ${m % 60}m left`;
};
setInterval(() => document.querySelectorAll('[data-due]').forEach(x => x.textContent = left(x.dataset.due)), 30000);
const due = b => {
  if (b.paid === 'Paid' || b.status === 'Cancelled') return '—';
  return `<span data-due="${b.due}">${left(b.due)}</span>`;
};
const table = (heads, rows) => rows.length ? `<div class="scroll"><table><thead><tr>${heads.map(h => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr data-row>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : '<p>Nothing here yet.</p>';
const tools = statuses => `<div class="bar"><input type="search" data-q placeholder="Search" aria-label="Search">${statuses ? `<select data-q aria-label="Status"><option value="">All statuses</option>${statuses.map(s => `<option>${s}</option>`).join('')}</select>` : ''}</div>`;
const act = (a, id, label) => `<button class="alt" data-a="${a}" data-id="${e(id)}">${label}</button>`;

// fields: [name, label, type, value] — password fields get a Show/Hide toggle.
// valid() and the server-error handler look up the .err span via closest('label'),
// so the extra .ctl wrapper around the input stays transparent to them.
const fields = list => list.map(([n, l, t = 'text', v = '']) => `<label class="fld"><span class="lbl">${l}</span><span class="ctl"><input name="${n}" type="${t}" value="${e(v)}" required ${t === 'password' ? 'minlength="8"' : ''} ${t === 'number' ? 'min="0"' : ''} ${t === 'tel' ? 'pattern="^\\+639\\d{9}$"' : ''}>${t === 'password' ? '<button type="button" class="peek" data-peek>Show</button>' : ''}</span><span class="err"></span></label>`).join('');
// Password show/hide is delegated, so views and modals never re-wire it.
document.addEventListener('click', ev => {
  const pk = ev.target.closest('[data-peek]');
  if (!pk) return;
  const inp = pk.closest('.ctl').querySelector('input');
  const show = inp.type === 'password';
  inp.type = show ? 'text' : 'password';
  pk.textContent = show ? 'Hide' : 'Show';
});
function valid(form) {
  let ok = true;
  form.querySelectorAll('input[name]').forEach(i => {
    i.setCustomValidity(i.type !== 'password' && i.required && !i.value.trim() ? 'This field is required.' : i.name === 'phone' && !/^\+639\d{9}$/.test(i.value) ? 'Use +639XXXXXXXXX.' : i.name === 'confirm' && i.value !== form.elements.password.value ? 'Passwords do not match.' : '');
    const out = i.closest('label')?.querySelector('.err');
    if (out) out.textContent = i.validationMessage;
    ok = i.checkValidity() && ok;
  });
  return ok;
}
// modal/onOk is now async-aware; pass an async fn and it awaits before close.
function modal(title, body, onOk, okText = 'Save') {
  const d = document.createElement('dialog');
  d.innerHTML = `<form novalidate><h2>${title}</h2>${body}<p><button>${okText}</button> <button type="button" class="alt">Cancel</button></p></form>`;
  document.body.append(d); d.showModal();
  d.onclose = () => d.remove();
  d.querySelector('.alt').onclick = () => d.close();
  const btn = d.querySelector('p button');
  btn.disabled = false;
  d.firstChild.onsubmit = async ev => {
    ev.preventDefault();
    if (!valid(ev.target)) return;
    btn.disabled = true; btn.textContent = 'Saving…';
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
const confirmBox = (text, fn) => modal('Please confirm', `<p>${text}</p>`, fn, 'Yes, continue');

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
  modal('Update ' + b.id, ['status', 'paid'].map(k => `<label>${k === 'paid' ? 'Payment' : 'Booking'}<select name="${k}">${(k === 'paid' ? ['Unpaid', 'Paid'] : ['Pending', 'Confirmed', 'Cancelled']).map(s => `<option ${s === (k === 'paid' ? b.paid : b.status) ? 'selected' : ''}>${s}</option>`).join('')}</select></label>`).join(''),
    async v => {
      const body = {};
      if (v.status && v.status !== b.status) body.status = v.status;
      if (v.paid && v.paid !== b.paid) body.payment = v.paid;
      if (Object.keys(body).length) await api('PUT', `/api/bookings/${b.id}`, body);
    });
}

// Invoice body. The printable invoice now shows the demo payment notice and
// (when paid) the payment reference and date. Director and owner both use it.
async function invoiceBody(b) {
  let pays = [];
  try { pays = (await api('GET', `/api/bookings/${b.id}/payments`)).payments || []; } catch {}
  const successPay = pays.find(p => p.result === 'Success');
  const pax = (await api('GET', `/api/bookings/${b.id}/passengers`)).passengers || [];
  const payLine = successPay
    ? `<p>Paid via ${e(successPay.method)} on ${successPay.created_at}. Reference ${e(successPay.reference)}.</p>`
    : (b.paid === 'Paid' ? '<p>Marked paid.</p>' : '');
  const payBtn = (b.paid !== 'Paid' && b.status !== 'Cancelled' && b.user === me?.email)
    ? `<p class="noprint"><button data-a="pay" data-id="${e(b.id)}">Pay now</button></p>` : '';
  return `<h1>Invoice INV-${e(b.id)}</h1><p>Booking ${e(b.id)}: ${e(pkg(b.pkg).name)}, departing ${e(b.date)}</p>
  ${table(['Item', 'Quantity', 'Unit price', 'Amount'], [['Tour fare', b.qty, peso(b.price), peso(b.price * b.qty)]])}
  <h2>Total ${peso(b.price * b.qty)}</h2><p>Booking ${badge(b.status)}, payment ${badge(b.paid)}. Time to pay: ${due(b)}</p>
  <p class="demo-pay"><strong>Demo payment. No real charge.</strong></p>
  ${payLine}${payBtn}
  <h2>Passengers</h2>${table(['Name', 'Birth date', ''], pax.map(p => [e(p.name), p.birth, `<span class="noprint">${act('pedit', p.id, 'Edit')}${(b.user === me?.email || meRole === 'director') && b.paid !== 'Paid' && b.status !== 'Cancelled' ? act('pdel', p.id, 'Remove') : ''}</span>`]))}
  <p class="noprint"><button data-a="print">Print invoice</button></p>`;
}

// Sort + filter delegation (unchanged behaviour, applied to [data-row] rows).
document.addEventListener('input', ev => {
  if (!ev.target.matches('[data-q], [data-max]')) return;
  const q = [...document.querySelectorAll('[data-q]')].map(i => i.value.toLowerCase());
  const first = document.querySelector('[data-q]');
  document.querySelectorAll('[data-row]').forEach(r => {
    if (!(first.compareDocumentPosition(r) & Node.DOCUMENT_POSITION_FOLLOWING)) return;
    const max = +document.querySelector('[data-max]')?.value || Infinity;
    r.hidden = +r.dataset.price > max || !q.every(x => r.textContent.toLowerCase().includes(x));
  });
});
document.addEventListener('click', async ev => {
  const th = ev.target.closest('th');
  if (th) {
    const body = th.closest('table').tBodies[0], i = th.cellIndex, dir = th.dataset.dir === '1' ? -1 : 1;
    th.dataset.dir = dir;
    body.append(...[...body.rows].sort((a, b) => dir * a.cells[i].textContent.localeCompare(b.cells[i].textContent, undefined, { numeric: true })));
  }
  const t = ev.target.closest('[data-a]');
  if (!t) return;
  const { a, id } = t.dataset;
  ev.preventDefault();
  try {
    if (a === 'print') { print(); return; }
    if (a === 'pay') { location.hash = `pay/${e(id)}`; return; }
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
      confirmBox(`Remove ${e(p.name)}?`, async () => {
        await api('DELETE', `/api/passengers/${p.id}`);
      });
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
