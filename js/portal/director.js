// Director portal views. Routes are hash-based: #login, #dashboard, #bookings,
// #packages, #departures, #passengers, #invoice/<id>.  Backed by the /api endpoints.
const actions = {
  logout() { confirmBox('Are you sure you want to log out?', async () => { await api('POST', '/api/logout', {}); me = null; location.hash = 'login'; }, 'Log out'); },
  knew: () => editPackage(), kedit: id => editPackage(_pkgMap.get(id)),
  dnew: () => editDeparture(), dedit: id => editDeparture(_depMap.get(id)),
  async kdel(id) {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    const r = await api('DELETE', `/api/packages/${encodeURIComponent(id)}`);
    notice(r.deactivated ? 'Package has bookings and was deactivated.' : 'Package deleted.');
  },
  async ddel(id) {
    const r = await api('DELETE', `/api/departures/${encodeURIComponent(id)}`);
    notice(r.deactivated ? 'Departure has bookings and was deactivated.' : 'Departure deleted.');
  },
  status(id) { const b = _bookingsMap.get(id); if (b) setStatusModal(b); }
};
let _depMap = new Map(), _bookingsMap = new Map();

function editPackage(p) {
  modal(p ? 'Edit package' : 'New package', `<p class="modal-intro">${p ? e(p.name) : 'New packages are inactive until you are ready to list them.'}</p>` + fields([['name', 'Name', 'text', p?.name], ['desc', 'Description', 'text', p?.desc], ['price', 'Price (₱)', 'number', p?.price], ['days', 'Days', 'number', p?.days], ['img', 'Image path', 'text', p?.img || 'assets/img/home/hero-bg.webp', 'assets/img/…'], ['stops', 'Stops (comma separated)', 'text', p?.stops]]), async v => {
    const body = { name: v.name, desc: v.desc, price: +v.price, days: Math.max(1, +v.days), img: v.img, stops: v.stops };
    if (p) await api('PUT', `/api/packages/${encodeURIComponent(p.id)}`, body);
    else await api('POST', '/api/packages', { ...body, id: v.name });
  });
}
function editDeparture(d) {
  modal(d ? 'Edit departure' : 'New departure', `<label class="fld"><span class="lbl">Package</span><span class="ctl"><select name="pkg">${_packages.map(p => `<option value="${e(p.id)}" ${p.id === d?.pkg ? 'selected' : ''}>${e(p.name)}</option>`).join('')}</select></span><span class="err"></span></label>` + fields([['date', 'Date', 'date', d?.date], ['slots', 'Available slots', 'number', d?.slots]]), async v => {
    const body = { pkg: v.pkg, date: v.date, slots: +v.slots };
    if (d) await api('PUT', `/api/departures/${d.id}`, body);
    else await api('POST', '/api/departures', body);
  });
}

const photo = p => p.img || 'assets/img/home/hero-bg.webp';
const statusCard = (title, text, href, label) => `<div class="wrap"><div class="card status-card" role="status"><img src="assets/icons/star-blue.png" alt=""><h1>${title}</h1><p>${text}</p><a class="btn btn-gold" href="${href}">${label}</a></div></div>`;
const pkgCell = p => `<span class="pkg-cell"><img src="${e(photo(p))}" alt="" loading="lazy"><span class="pc-t"><b>${e(p.name)}</b><span>${p.days ? plural(p.days, 'day') : 'Package'}</span></span></span>`;
const rows = list => table(['Reference', 'Customer', 'Package', 'Departure', 'Travelers', 'Status', 'Payment', ''], list.map(b => [
  `<b>${e(b.id)}</b>`,
  `<span class="cell-wrap">${e(b.user)}</span>`,
  { html: pkgCell(pkg(b.pkg)), value: pkg(b.pkg).name },
  { html: dayFmt(b.date), value: b.date },
  { html: b.qty, cls: 'num' },
  badge(b.status),
  payBadge(b.paid),
  { html: `<span class="row-actions"><a class="btn btn-sm btn-line" href="#invoice/${encodeURIComponent(b.id)}">View</a>${act('status', b.id, 'Update')}</span>`, cls: 'act' }
]));
const pageHead = (kicker, title, sub, who = true) => `<header class="page-head"><div><p class="kicker">${kicker}</p><h1>${title}</h1>${sub ? `<p class="page-sub">${sub}</p>` : ''}</div>${who && me ? `<div class="account-chip"><span class="avatar" aria-hidden="true">${e(initials(me.name || me.email))}</span><div><b>${e(me.name || me.email)}</b><span>${e(me.email)}</span></div></div>` : ''}</header>`;
const chipTxt = p => (p.active ? '' : badge('Inactive'));

const views = {
  login: () => `<div class="gate staff"><div class="gate-inner"><div class="gate-grid">
    <div class="gate-staff-head"><p class="eyebrow">Seven Winds · Staff area</p><h1>Director’s office</h1></div>
    <section class="gate-card" aria-labelledby="gate-h"><p class="kicker">Director sign-in</p><h2 class="star-title" id="gate-h"><img src="assets/icons/star-blue.png" alt="">Manage the agency</h2><p class="gate-sub">Sign in with your director account to manage packages, departures, bookings and payments.</p>
    <form id="f" novalidate>${fields([['email', 'Administrator email', 'email'], ['password', 'Password', 'password']])}<button type="submit" class="btn btn-gold btn-lg btn-block">Enter office</button></form>
    <p class="fineprint">Authorized staff only. Director accounts are created by the agency owner.</p></section>
  </div></div></div>`,

  async dashboard() {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    const t = (await api('GET', '/api/dashboard')).totals;
    const b = (await api('GET', '/api/bookings')).bookings || [];
    _bookingsMap = new Map(b.map(x => [x.id, x]));
    const pending = b.filter(x => x.status === 'Pending');
    const recent = b.slice(0, 8);
    const tiles = [['star-blue', b.length, 'Total bookings'], ['calendar-purple', t.pending, 'Pending'], ['focus-purple', t.confirmed, 'Confirmed'], ['airplane', t.active_packages, 'Active packages']]
      .map(([ic, n, l]) => `<div class="tile"><span class="tile-ic"><img src="assets/icons/${ic}.png" alt=""></span><div><b>${n}</b><span>${l}</span></div></div>`).join('')
      + `<div class="tile wide money"><span class="tile-ic"><img src="assets/icons/coins-purple.png" alt=""></span><div><b>${peso(t.revenue)}</b><span>Revenue (paid bookings)</span></div></div>`;
    return wrap(`
  ${pageHead('Director’s office', 'Dashboard', `Bookings, payments and tour inventory across the seven nations, as of ${dateFmt(new Date().toISOString().slice(0, 10))}.`)}
  <div class="tiles five">${tiles}</div>
  <section class="section"><div class="section-head"><h2 class="star-title"><img src="assets/icons/star-blue.png" alt="">Booking queue</h2><a class="more" href="#bookings">All bookings</a></div>
    <p class="queue-note">Bookings awaiting confirmation. Customers pay within 3 days of booking.</p>
    ${pending.length ? `<div class="card table-card">${rows(pending)}</div>` : `<div class="card">${emptyState('The queue is clear', 'No bookings are waiting for confirmation.')}</div>`}</section>
  <section class="section"><div class="section-head"><h2 class="star-title"><img src="assets/icons/star-blue.png" alt="">Recent activity</h2><a class="more" href="#bookings">All bookings</a></div>
    <p class="queue-note">The latest bookings, newest first. Open All bookings for search and filters.</p>
    ${recent.length ? `<div class="card table-card">${rows(recent)}</div>` : `<div class="card">${emptyState('No bookings yet', 'Customer bookings appear here as soon as they are made.')}</div>`}</section>`);
  },

  async bookings() {
    const b = (await api('GET', '/api/bookings')).bookings || [];
    _bookingsMap = new Map(b.map(x => [x.id, x]));
    return wrap(`
  ${pageHead('Director’s office', 'Bookings', 'Every booking with its customer, departure and payment state. Use Update to confirm, cancel or mark as paid.')}
  ${tools(['Pending', 'Confirmed', 'Cancelled'], 'Search reference, customer or package')}${statusPill('bookings')}
  ${b.length ? `<div class="card table-card">${rows(b)}</div>` : `<div class="card">${emptyState('No bookings yet', 'Customer bookings appear here as soon as they are made.', '<a class="btn btn-gold" href="#departures">Departures &amp; slots</a>')}</div>`}
  ${b.length ? noMatch('No bookings match your search.') : ''}`);
  },

  async packages() {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    return wrap(`
  ${pageHead('Director’s office', 'Tour packages', 'The seven tours customers can book. A package with bookings is deactivated rather than deleted.')}
  <div class="page-tools"><button type="button" class="btn btn-gold" data-a="knew">New package</button></div>
  ${tools([], 'Search name, description or stop')}${statusPill('tour packages')}
  ${_packages.length ? `<div class="card table-card">${table(['Package', 'Description', 'Price', 'Days', ''], _packages.map(p => [
    { html: pkgCell(p) + chipTxt(p), value: p.name },
    { html: `<span class="cell-wrap">${e(p.desc)}</span>` },
    { html: peso(p.price), value: p.price, cls: 'num' },
    { html: p.days, cls: 'num' },
    { html: `<span class="row-actions">${act('kedit', p.id, 'Edit')}${act('kdel', p.id, 'Delete', 'btn-line danger')}</span>`, cls: 'act' }
  ]))}</div>${noMatch('No packages match your search.')}` : `<div class="card">${emptyState('No packages yet', 'Create the first tour package for the public list.', '<button type="button" class="btn btn-gold" data-a="knew">New package</button>')}</div>`}`);
  },

  async departures() {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    const d = (await api('GET', '/api/departures?all=1')).departures || [];
    // String keys: data-id attributes are strings; a numeric Map key would
    // make _depMap.get('5') miss and silently open the "New departure" form.
    _depMap = new Map(d.map(x => [String(x.id), x]));
    return wrap(`
  ${pageHead('Director’s office', 'Departures and slots', 'Every scheduled departure with its remaining slots. Open means plenty of slots, Limited three or fewer.')}
  <div class="page-tools"><button type="button" class="btn btn-gold" data-a="dnew">New departure</button></div>
  ${tools([], 'Search date or package')}${statusPill('departures')}
  ${d.length ? `<div class="card table-card">${table(['Departure', 'Package', 'Slots', 'Availability', ''], d.map(x => [
    { html: dayFmt(x.date), value: x.date },
    { html: pkgCell(pkg(x.pkg)), value: pkg(x.pkg).name },
    { html: x.slots, cls: 'num' },
    badge(x.slots === 0 ? 'Full' : x.slots <= 3 ? 'Limited' : 'Open'),
    { html: `<span class="row-actions">${act('dedit', x.id, 'Edit')}${act('ddel', x.id, 'Delete', 'btn-line danger')}</span>`, cls: 'act' }
  ]))}</div>${noMatch('No departures match your search.')}` : `<div class="card">${emptyState('No departures yet', 'Schedule the first departure so customers can book.', '<button type="button" class="btn btn-gold" data-a="dnew">New departure</button>')}</div>`}`);
  },

  async passengers() {
    const b = (await api('GET', '/api/bookings')).bookings || [];
    const all = [];
    for (const bk of b) {
      const pax = (await api('GET', `/api/bookings/${bk.id}/passengers`)).passengers || [];
      all.push(...pax);
    }
    return wrap(`
  ${pageHead('Director’s office', 'Passengers', 'Everyone traveling on the agency’s bookings, with the invoice each name belongs to.')}
  ${tools([], 'Search name or booking')}${statusPill('passengers')}
  ${all.length ? `<div class="card table-card">${table(['Name', 'Birth date', 'Booking', ''], all.map(p => [`<b>${e(p.name)}</b>`, dateFmt(p.birth), `<a class="link" href="#invoice/${encodeURIComponent(p.bid)}">${e(p.bid)}</a>`, { html: act('pedit', p.id, 'Edit') + act('pdel', p.id, 'Remove', 'btn-line danger'), cls: 'act' }]))}</div>${noMatch('No passengers match your search.')}` : `<div class="card">${emptyState('No passenger records', 'Names appear here once customers book a tour.', '<a class="btn btn-gold" href="#bookings">Go to bookings</a>')}</div>`}`);
  },

  async invoice(id) {
    const r = await api('GET', `/api/bookings/${encodeURIComponent(id)}`).catch(() => null);
    if (!r?.booking) return statusCard('Booking not found', 'This reference does not exist.', '#bookings', 'Back to bookings');
    const b = r.booking, p = pkg(b.pkg);
    let pays = [];
    try { pays = (await api('GET', `/api/bookings/${id}/payments`)).payments || []; } catch {}
    const body = await invoiceBody(b);
    return wrap(pageHead('Director’s office', `Invoice ${e(b.id)}`, `${e(p.name)} · ${e(b.user)} · ${plural(b.qty, 'traveler')}`) + body + (pays.length ? `<section class="section"><div class="section-head"><h2 class="star-title"><img src="assets/icons/star-blue.png" alt="">Payment history</h2></div><div class="card table-card">${table(['Reference', 'Amount', 'Method', 'Result', 'Date'], pays.map(p => [e(p.reference), { html: peso(p.amount), cls: 'num' }, e(p.method), badge(p.result === 'Success' ? 'Paid' : 'Failed'), { html: stampFmt(p.created_at), value: p.created_at }]))}</div></section>` : ''));
  }
};

const TITLES = { login: 'Director’s office', dashboard: 'Dashboard', bookings: 'Bookings', packages: 'Tour packages', departures: 'Departures', passengers: 'Passengers', invoice: 'Invoice' };
const NAV = [['dashboard', 'Dashboard'], ['bookings', 'Bookings', ['invoice']], ['packages', 'Tour packages'], ['departures', 'Departures'], ['passengers', 'Passengers']];
let seq = 0, shownHash;

async function render() {
  let [page, arg] = location.hash.slice(1).split('/');
  try { [page, arg] = decodeURIComponent(location.hash.slice(1)).split('/'); } catch {} // malformed % sequences fall back to the raw hash
  if (!views[page]) page = 'dashboard';
  if (!me && page !== 'login') { location.replace('#login'); return; }
  if (me && meRole !== 'director' && page !== 'login') {
    // A customer is logged in but on the director portal -> send them home.
    location.href = 'customer.html'; return;
  }
  const turn = ++seq;  // a newer navigation wins; a slow stale fetch must not overwrite it
  document.body.dataset.page = page;
  if (location.hash !== shownHash) { scrollTo(0, 0); shownHash = location.hash; }
  setTitle(page === 'invoice' ? `Invoice ${arg}` : TITLES[page]);
  renderNav(!me ? guestNav(page) : siteNav(NAV, page));
  $('#view').innerHTML = loading();
  try {
    const out = await views[page](arg);
    if (turn !== seq) return;
    if (out !== undefined) $('#view').innerHTML = out;
  } catch (err) {
    if (turn !== seq) return;
    $('#view').innerHTML = errorState(err.message);
    if (err.status === 401 || err.status === 403) { me = null; location.replace('#login'); return; }
  }
  applyFilters();
  const f = $('#f');
  if (f) f.onsubmit = async ev => {
    ev.preventDefault();
    if (!valid(f)) return;
    const btn = f.querySelector('button[type="submit"]'); btn.disabled = true; btn.textContent = 'Please wait…';
    try {
      const v = Object.fromEntries(new FormData(f));
      await api('POST', '/api/login', { email: v.email, password: v.password });
      me = (await api('GET', '/api/me')).user; meRole = me.role;
      if (meRole !== 'director') { notice('This account is not a director.'); await api('POST', '/api/logout', {}); me = null; return; }
      location.hash = 'dashboard';
    } catch (err) { notice(err.message); }
    finally { btn.disabled = false; btn.textContent = 'Enter office'; }
  };
}
(async () => { await bootAuth(); try { await loadPackages(); } catch {} addEventListener('hashchange', render); await render(); })();
