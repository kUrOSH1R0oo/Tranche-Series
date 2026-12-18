// Director portal views. Backed by the /api endpoints; mock data removed.
const actions = {
  async logout() { await api('POST', '/api/logout', {}); me = null; location.hash = 'login'; },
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
  modal(p ? 'Edit package' : 'New package', fields([['name', 'Name', 'text', p?.name], ['desc', 'Description', 'text', p?.desc], ['price', 'Price (₱)', 'number', p?.price], ['days', 'Days', 'number', p?.days], ['img', 'Image path', 'text', p?.img || 'assets/img/home/hero-bg.webp'], ['stops', 'Stops (comma separated)', 'text', p?.stops]]), async v => {
    const body = { name: v.name, desc: v.desc, price: +v.price, days: Math.max(1, +v.days), img: v.img, stops: v.stops };
    if (p) await api('PUT', `/api/packages/${encodeURIComponent(p.id)}`, body);
    else await api('POST', '/api/packages', { ...body, id: v.name });
  });
}
function editDeparture(d) {
  modal(d ? 'Edit departure' : 'New departure', `<label>Package<select name="pkg">${_packages.map(p => `<option value="${e(p.id)}" ${p.id === d?.pkg ? 'selected' : ''}>${e(p.name)}</option>`).join('')}</select></label>` + fields([['date', 'Date', 'date', d?.date], ['slots', 'Available slots', 'number', d?.slots]]), async v => {
    const body = { pkg: v.pkg, date: v.date, slots: +v.slots };
    if (d) await api('PUT', `/api/departures/${d.id}`, body);
    else await api('POST', '/api/departures', body);
  });
}
const inUse = (b, f) => b.status !== 'Cancelled' && f(b);
const rows = list => table(['Reference', 'Customer', 'Package', 'Departure', 'Travelers', 'Status', 'Payment', ''], list.map(b => [b.id, e(b.user), e(pkg(b.pkg).name), b.date, b.qty, badge(b.status), badge(b.paid), `<a class="btn alt" href="#invoice/${b.id}">View</a>${act('status', b.id, 'Update')}`]));
const views = {
  login: () => `<div class="gate dir"><section class="auth dir"><p class="eyebrow">Seven Winds · Staff area</p><h1>Director’s office</h1><p class="lead">Sign in with your director account to manage packages, departures, bookings and payments.</p><form id="f" novalidate>${fields([['email', 'Administrator email', 'email'], ['password', 'Password', 'password']])}<button type="submit" class="cta">Enter office</button></form><p class="fineprint">Authorized staff only. Director accounts are created with the manage CLI by the agency owner.</p></section></div>`,
  async dashboard() {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    const t = (await api('GET', '/api/dashboard')).totals;
    const b = (await api('GET', '/api/bookings')).bookings || [];
    _bookingsMap = new Map(b.map(x => [x.id, x]));
    const k = [['Total bookings', b.length], ['Pending', t.pending], ['Confirmed', t.confirmed], ['Active packages', t.active_packages], ['Revenue (paid)', peso(t.revenue)]];
    return `<h1>Dashboard</h1><div class="kpi">${k.map(([l, v]) => `<div><b>${v}</b>${l}</div>`).join('')}</div><h2>Booking queue</h2>${rows(b.filter(x => x.status === 'Pending'))}<h2>Recent activity</h2>${tools(['Pending', 'Confirmed', 'Cancelled'])}${rows(b.slice(0, 8))}`;
  },
  async bookings() {
    const b = (await api('GET', '/api/bookings')).bookings || [];
    _bookingsMap = new Map(b.map(x => [x.id, x]));
    return `<h1>Bookings</h1>${tools(['Pending', 'Confirmed', 'Cancelled'])}${rows(b)}`;
  },
  async packages() {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    return `<h1>Tour packages</h1><p><button data-a="knew">New package</button></p>${tools()}${table(['Image', 'Name', 'Description', 'Price', 'Days', ''], _packages.map(p => [`<img src="${e(p.img)}" alt="" width="64">`, e(p.name), e(p.desc), peso(p.price), p.days, act('kedit', p.id, 'Edit') + act('kdel', p.id, 'Delete')]))}`;
  },
  async departures() {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    const d = (await api('GET', '/api/departures?all=1')).departures || [];
    // String keys: data-id attributes are strings; a numeric Map key would
    // make _depMap.get('5') miss and silently open the "New departure" form.
    _depMap = new Map(d.map(x => [String(x.id), x]));
    return `<h1>Departures and slots</h1><p><button data-a="dnew">New departure</button></p>${tools()}${table(['Date', 'Package', 'Slots', 'Availability', ''], d.map(x => [x.date, e(pkg(x.pkg).name), x.slots, badge(x.slots === 0 ? 'Full' : x.slots <= 3 ? 'Limited' : 'Confirmed').replace('>Confirmed', '>Open'), act('dedit', x.id, 'Edit') + act('ddel', x.id, 'Delete')]))}`;
  },
  async passengers() {
    const b = (await api('GET', '/api/bookings')).bookings || [];
    const all = [];
    for (const bk of b) {
      const pax = (await api('GET', `/api/bookings/${bk.id}/passengers`)).passengers || [];
      all.push(...pax);
    }
    return `<h1>Passengers</h1>${tools()}${table(['Name', 'Birth date', 'Booking', ''], all.map(p => [e(p.name), p.birth, `<a href="#invoice/${p.bid}"><u>${p.bid}</u></a>`, act('pedit', p.id, 'Edit') + act('pdel', p.id, 'Remove')]))}`;
  },
  async invoice(id) {
    const r = await api('GET', `/api/bookings/${encodeURIComponent(id)}`).catch(() => null);
    if (!r?.booking) return '<h1>Booking not found</h1>';
    let pays = [];
    try { pays = (await api('GET', `/api/bookings/${id}/payments`)).payments || []; } catch {}
    const body = await invoiceBody(r.booking);
    return body + (pays.length ? `<h2>Payment history</h2>${table(['Reference', 'Amount', 'Method', 'Result', 'Date'], pays.map(p => [e(p.reference), peso(p.amount), e(p.method), badge(p.result === 'Success' ? 'Paid' : 'Failed'), p.created_at]))}` : '');
  }
};
async function render() {
  let [page, arg] = location.hash.slice(1).split('/');
  if (!views[page]) page = 'dashboard';
  if (!me && page !== 'login') { location.replace('#login'); return; }
  if (me && meRole !== 'director' && page !== 'login') {
    // A customer is logged in but on the director portal -> send them home.
    location.href = 'customer.html'; return;
  }
  $('#nav').hidden = page === 'login';
  $('#shell').className = page === 'login' ? '' : 'admin';
  $('#nav').innerHTML = '<b>Director portal</b>' + ['dashboard', 'bookings', 'packages', 'departures', 'passengers'].map(n => `<a href="#${n}" ${n === page ? 'aria-current="page"' : ''}>${n[0].toUpperCase() + n.slice(1)}</a>`).join('') + '<a href="index.html">Public site</a><button data-a="logout">Log out</button>';
  $('#view').innerHTML = loading();
  try {
    const out = await views[page](arg);
    if (out !== undefined) $('#view').innerHTML = out;
  } catch (err) {
    $('#view').innerHTML = errorState(err.message);
    if (err.status === 401 || err.status === 403) { me = null; location.replace('#login'); }
  }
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
(async () => { await bootAuth(); try { await loadPackages(); } catch {}; addEventListener('hashchange', render); await render(); })();
