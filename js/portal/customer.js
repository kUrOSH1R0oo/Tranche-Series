// Customer portal views. Backed by the /api endpoints; mock data removed.
const actions = {
  async logout() { await api('POST', '/api/logout', {}); me = null; location.hash = 'login'; },
  cancel(id) { confirmBox('Cancel this booking?', async () => { await api('POST', `/api/bookings/${id}/cancel`, {}); }); }
};
const mine = async () => (await api('GET', '/api/bookings')).bookings || [];
const list = rows => table(['Reference', 'Package', 'Departure', 'Status', 'Payment', 'Deadline', ''], rows.map(b => [b.id, e(pkg(b.pkg).name), b.date, badge(b.status), badge(b.paid), due(b), `<a class="btn alt" href="#invoice/${b.id}">Details</a>${b.status === 'Pending' && b.paid !== 'Paid' ? act('cancel', b.id, 'Cancel') : ''}`]));
const openDeps = async id => (await api('GET', `/api/packages/${encodeURIComponent(id)}/departures`)).departures.filter(d => d.date >= later(0));

// Landing-page artwork per nation: tagline, then photos in itinerary order.
const ART = {
  Mondstadt: ['The City of Freedom', 'nations/cider-lake.webp', 'nations/windrise.webp', 'nations/grand-cathedral.webp'],
  Liyue: ['The Harbor of Stone & Commerce', 'nations/liyue-harbor.webp', 'nations/mount-aocang.webp', 'nations/wangshu-inn.webp'],
  Inazuma: ['The Realm of Eternal Thunder', 'inazuma/ritou.png', 'inazuma/grand-narukami-shrine.png', 'inazuma/about.png'],
  Sumeru: ['The City of Wisdom & Rainforest Retreat', 'nations/sumeru-city.webp', 'nations/gandharva-ville.webp', 'nations/caravan-ribat.webp'],
  Fontaine: ['The Capital of Justice, Steam, and Aquanics', 'fontaine/court-of-fontaine.webp', 'fontaine/opera-epiclese.webp', 'fontaine/lucine-fountain.webp'],
  Natlan: ['The Land of Ash, Hot Springs, & Valor', 'natlan/tepeacac.webp', 'natlan/echoes-canyon.webp', 'natlan/springs-basin.webp'],
  Snezhnaya: ['The Eternal White Tundra', 'snezhnaya/zapolyarny-palace.webp', 'snezhnaya/frost-bound-valleys.webp', 'snezhnaya/glacial-outposts.webp']
};
const crest = id => ART[id] ? `<img class="crest" src="assets/icons/${id.toLowerCase()}.png" alt="">` : '';
const title = t => `<h1 class="star-title"><img src="assets/icons/star-blue.png" alt="">${t}</h1>`;
const gate = (heading, body) => `<div class="gate"><aside class="gate-art"><p class="gate-tag">Your gateway to<br><em>the seven nations</em></p><img src="assets/img/home/gate.png" alt="The gate to the seven nations"><ul class="gate-points"><li>Your slots are held the moment you book</li><li>Pay within 3 days — GCash, card or bank transfer</li><li>Cancel for free any time before payment</li></ul></aside><section class="auth"><p class="eyebrow">Seven Winds Travel &amp; Tours</p><h1>${heading}</h1>${body}</section></div>`;

const views = {
  login: () => gate('Welcome back', `<p class="lead">Sign in to manage your bookings, passengers, invoices and payments.</p><form id="f" novalidate>${fields([['email', 'Email', 'email'], ['password', 'Password', 'password']])}<div class="row-between"><label class="chk"><input type="checkbox" name="remember">Remember me</label><button type="button" class="linklike" id="forgot">Forgot password?</button></div><button type="submit" class="cta">Log in</button></form><p class="switch">New here? <a href="#register">Create an account</a></p><p class="fineprint">Protected by session cookies and CSRF tokens. Demo site — payments are simulated and no real charge is ever made.</p>`),
  register: () => gate('Create your account', `<p class="lead">Book trips in minutes. Passwords need at least 8 characters and are hashed before storage.</p><form id="f" novalidate>${fields([['name', 'Full name'], ['email', 'Email', 'email'], ['phone', 'Contact number', 'tel', '+63'], ['password', 'Password', 'password'], ['confirm', 'Confirm password', 'password']])}<button type="submit" class="cta">Register</button></form><p class="switch">Already have an account? <a href="#login">Sign in</a></p>`),
  async dashboard() {
    const b = await mine(), u = me, next = b.filter(x => x.status !== 'Cancelled' && x.date >= later(0)).sort((x, y) => x.date.localeCompare(y.date))[0];
    return `<h1>Hello, ${e(u?.name || me?.email)}</h1><div class="kpi">${['Pending', 'Confirmed'].map(s => `<div><b>${b.filter(x => x.status === s).length}</b>${s}</div>`).join('')}<div><b>${b.length}</b>All bookings</div></div>
    <h2>Next trip</h2>${next ? `<a class="banner trip" href="#invoice/${next.id}" style="background-image:linear-gradient(#20205033,#202050dd),url('${encodeURI(pkg(next.pkg).img || '')}')"><h3>${e(pkg(next.pkg).name)}</h3>Departs ${next.date}. View booking</a>` : '<p>No upcoming trip.</p>'}<h2>Recent bookings</h2>${list(b.slice(0, 5))}<p><a class="btn" href="#packages">Browse packages</a> <a class="btn alt" href="#bookings">My bookings</a></p>`;
  },
  async packages() {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    const cards = await Promise.all(_packages.filter(p => p.active).map(async p => {
      const deps = await openDeps(p.id);
      const d = deps.sort((x, y) => x.date.localeCompare(y.date))[0];
      return `<a class="card" data-row data-price="${p.price}" href="#package/${e(p.id)}"><img class="photo" src="${e(p.img)}" alt=""><div>${crest(p.id)}<h2>${e(p.name)}</h2><p>${e(ART[p.id]?.[0] || '')}</p><p>${e(p.desc)}</p><p><b>${peso(p.price)}</b> per person, ${p.days} days</p><p>${d ? `Next: ${d.date}, ${d.slots} slots` : 'No departures yet'}</p></div></a>`;
    }));
    return `${title('Tour packages')}<p>Seven unique islands. Seven unforgettable journeys.</p><div class="bar"><input type="search" data-q placeholder="Search nation or interest" aria-label="Search"><select data-q aria-label="Length"><option value="">Any length</option>${[3, 4, 5, 6].map(n => `<option>${n} days</option>`).join('')}</select><select data-max aria-label="Budget"><option value="">Any budget</option>${[14000, 16000, 18000, 20000].map(n => `<option value="${n}">Up to ${peso(n)}</option>`).join('')}</select></div><div class="cat">${cards.join('')}</div>`;
  },
  async package(id) {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    const p = pkg(id), stops = p.stops.split(', ');
    const deps = await openDeps(id);
    return `<header class="banner" style="background-image:linear-gradient(#20205033,#202050dd),url('${encodeURI(p.img || '')}')">${crest(p.id)}<h1>${e(p.name)}</h1><p>${e(ART[p.id]?.[0] || p.desc)}</p><p><b>${peso(p.price)}</b> per person, ${p.days} days</p><a class="btn" href="#package/${e(id)}" onclick="document.getElementById('dates').scrollIntoView();return false">See departures</a></header><p>${e(p.desc)}</p>${title('Itinerary')}<ol class="stops">${Array.from({ length: p.days }, (_, i) => `<li>${ART[id]?.[i + 1] ? `<img src="assets/img/${ART[id][i + 1]}" alt="">` : ''}<h3>Day ${i + 1}: ${e(stops[i] || (i === p.days - 1 ? 'Departure' : 'Free day'))}</h3></li>`).join('')}</ol>
    <h2>Included</h2><p>Accommodation, guided visits, local transfers and itinerary planning.</p><h2>Not included</h2><p>Travel to the starting point, unlisted meals, add-ons and permit fees.</p><h2>Price</h2><p>${peso(p.price)} per person for the core package.</p>
    <h2 id="dates">Departures</h2>${table(['Date', 'Slots', ''], deps.map(d => [d.date, d.slots || badge('Full'), d.slots ? `<a class="btn" href="#book/${encodeURIComponent(d.id)}">Book</a>` : '']))}`;
  },
  async book(id) {
    const d = await api('GET', `/api/departures/${encodeURIComponent(id)}`).catch(() => null);
    const p = d ? pkg(d.departure.pkg) : null;
    if (!d?.departure?.slots) return '<h1>Departure unavailable</h1><a href="#packages">Back to packages</a>';
    const dep = d.departure;
    // Stash the fetched departure so the price estimate below needs no second fetch.
    window.currentDep = dep;
    return `<h1>Book ${e(p.name)}</h1><p>Departs ${dep.date}, ${dep.slots} slots left. Invoice reference is issued on confirmation.</p><form id="f" novalidate><label>Travelers<select name="qty">${Array.from({ length: Math.min(dep.slots, 20) }, (_, i) => `<option>${i + 1}</option>`).join('')}</select></label><div id="pax"></div><h2 id="total"></h2><button type="submit">Review booking</button></form>`;
  },
  async bookings() {
    const b = await mine();
    return `<h1>My bookings</h1>${tools(['Pending', 'Confirmed', 'Cancelled'])}${list(b)}`;
  },
  async passengers() {
    const b = await mine();
    const allPax = [];
    for (const bk of b) {
      const pax = (await api('GET', `/api/bookings/${bk.id}/passengers`)).passengers || [];
      allPax.push(...pax.map(p => ({ ...p, ref: bk.id })));
    }
    return `<h1>Passenger records</h1>${tools()}${table(['Name', 'Birth date', 'Booking', ''], allPax.map(p => [e(p.name), p.birth, `<a href="#invoice/${p.bid}"><u>${p.bid}</u></a>`, act('pedit', p.id, 'Edit') + act('pdel', p.id, 'Remove')]))}<h2>Add a passenger</h2>${b.filter(x => x.status !== 'Cancelled' && x.paid !== 'Paid').map(x => act('padd', x.id, 'To ' + x.id)).join(' ')}`;
  },
  async invoice(id) {
    const r = await api('GET', `/api/bookings/${encodeURIComponent(id)}`).catch(() => null);
    if (!r?.booking) return '<h1>Booking not found</h1>';
    return await invoiceBody(r.booking);
  },
  async pay(id) {
    // Demo payment screen. The server takes the amount from the booking.
    const r = await api('GET', `/api/bookings/${encodeURIComponent(id)}`).catch(() => null);
    if (!r?.booking) return '<h1>Booking not found</h1>';
    const b = r.booking;
    if (b.paid === 'Paid') return `<h1>Already paid</h1><p>This booking is already paid.</p><a class="btn" href="#invoice/${b.id}">Back to invoice</a>`;
    if (b.status === 'Cancelled') return `<h1>Cannot pay</h1><p>This booking has been cancelled.</p><a class="btn" href="#invoice/${b.id}">Back to invoice</a>`;
    if (left(b.due) === 'Deadline passed') return `<h1>Deadline passed</h1><p>The payment window for this booking has closed. Book again or contact us.</p><a class="btn" href="#invoice/${b.id}">Back to invoice</a>`;
    return `<h1>Pay booking ${e(b.id)}</h1>
    <p class="demo-pay"><strong>Demo payment. No real charge.</strong></p>
    <p>Total due: <b>${peso(b.price * b.qty)}</b> (${b.qty} × ${peso(b.price)}). No card numbers, account numbers, PINs or OTPs are requested.</p>
    <form id="f" novalidate>
      <label>Method<select name="method"><option>GCash</option><option>Card</option><option>Bank transfer</option></select></label>
      <label>Simulated result<select name="result"><option>Success</option><option>Failed</option></select></label>
      <button type="submit">Pay now</button>
    </form>
    <p><a class="btn alt" href="#invoice/${b.id}">Back to invoice</a></p>`;
  }
};

async function render() {
  let [page, arg] = location.hash.slice(1).split('/');
  try { [page, arg] = decodeURIComponent(location.hash.slice(1)).split('/'); } catch {} // malformed % sequences fall back to the raw hash
  if (!views[page]) page = 'dashboard';
  const auth = page === 'login' || page === 'register';
  if (!me && !auth) { location.replace('#login'); return; }
  if (me && auth) { location.replace('#dashboard'); return; }
  document.body.dataset.page = page;
  $('#nav').innerHTML = `<b><img src="assets/icons/logo.png" alt="">Seven Winds</b><a href="index.html">Home</a>` + (auth || !me ? '' : ['dashboard', 'packages', 'bookings', 'passengers'].map(n => `<a href="#${n}" ${n === page ? 'aria-current="page"' : ''}>${n[0].toUpperCase() + n.slice(1)}</a>`).join('') + act('logout', '', 'Log out').replace('alt', ''));
  $('#view').innerHTML = loading();
  try {
    const out = await views[page](arg);
    if (out !== undefined) $('#view').innerHTML = out;
  } catch (err) {
    $('#view').innerHTML = errorState(err.message);
    if (err.status === 401) { me = null; location.replace('#login'); }
  }
  const f = $('#f');
  if (!f) { if ($('#forgot')) $('#forgot').onclick = () => notice('Password reset is not available. Contact us to reset your password.'); return; }
  if ($('#forgot')) $('#forgot').onclick = () => notice('Password reset is not available. Contact us to reset your password.');
  if (page === 'book') {
    // Show per-traveler name/birth fields + running total (estimate only; the
    // server computes the final price).
    const draw = () => {
      const sel = f.elements.qty, pax = document.getElementById('pax'), total = document.getElementById('total');
      if (!sel || !pax || !total) return;  // the user navigated away mid-fetch
      const n = +sel.value;
      pax.innerHTML = Array.from({ length: n }, (_, i) => fields([['name' + i, `Passenger ${i + 1} name`], ['birth' + i, 'Birth date', 'date']])).join('');
      const price = pkg(window.currentDep?.pkg).price;
      total.textContent = `${n} × ${peso(price)} = ${peso(n * price)} (final price set by the server)`;
    };
    f.elements.qty.onchange = draw;
    // views.book() already stashed the departure; refetch only if it is stale.
    if (String(window.currentDep?.id) === String(arg)) draw();
    else api('GET', `/api/departures/${encodeURIComponent(arg)}`)
      .then(d => { window.currentDep = d.departure; draw(); }).catch(() => {});
  }
  f.onsubmit = async ev => {
    ev.preventDefault();
    if (!valid(f)) return;
    const v = Object.fromEntries(new FormData(f));
    const btn = f.querySelector('button[type="submit"]'); btn.disabled = true; btn.textContent = 'Please wait…';
    try {
      if (page === 'login') {
        await api('POST', '/api/login', { email: v.email, password: v.password, remember: !!v.remember });
        me = (await api('GET', '/api/me')).user; meRole = me.role;
        location.hash = 'dashboard';
      } else if (page === 'register') {
        await api('POST', '/api/register', { name: v.name, email: v.email, phone: v.phone, password: v.password, confirm: v.confirm });
        me = (await api('GET', '/api/me')).user; meRole = me.role;
        location.hash = 'dashboard';
      } else if (page === 'pay') {
        const r = await api('POST', `/api/bookings/${encodeURIComponent(arg)}/pay`, { method: v.method, result: v.result });
        notice(r.payment.result === 'Success' ? `Payment recorded. Reference ${r.payment.reference}.` : 'Payment attempt recorded as Failed.');
        location.hash = 'invoice/' + arg;
      } else {
        // Booking creation: server counts passengers and sets the price.
        const qty = +v.qty, pax = [];
        for (let i = 0; i < qty; i++) pax.push({ name: v['name' + i], birth: v['birth' + i] });
        modal('Confirm booking', `<p>${qty} traveler(s). No payment is taken now; you pay from the invoice.</p>`, async () => {
          const r = await api('POST', '/api/bookings', { departure_id: +arg, passengers: pax });
          location.hash = 'invoice/' + r.booking.id;
        }, 'Confirm');
      }
    } catch (err) {
      if (err.fields) {
        Object.entries(err.fields).forEach(([k, msg]) => {
          const field = f.elements[k];
          if (field) { field.setCustomValidity(typeof msg === 'string' ? msg : ''); const out = field.closest('label')?.querySelector('.err'); if (out) out.textContent = msg; }
        });
      } else notice(err.message);
    } finally {
      btn.disabled = false; btn.textContent = page === 'pay' ? 'Pay now' : (page === 'login' ? 'Log in' : page === 'register' ? 'Register' : 'Review booking');
    }
  };
}
(async () => { await bootAuth(); try { await loadPackages(); } catch {}; addEventListener('hashchange', render); await render(); })();
