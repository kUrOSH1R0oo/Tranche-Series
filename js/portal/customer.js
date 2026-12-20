// Customer portal views. Routes are hash-based: #login, #register, #dashboard,
// #packages, #package/<id>, #book/<departure id>, #bookings, #passengers,
// #invoice/<booking id>, #pay/<booking id>.  Backed by the /api endpoints.
const actions = {
  logout() { confirmBox('Are you sure you want to log out?', async () => { await api('POST', '/api/logout', {}); me = null; location.hash = 'login'; }, 'Log out'); },
  cancel(id) { confirmBox('Cancel this booking?', async () => { await api('POST', `/api/bookings/${id}/cancel`, {}); }, 'Cancel booking'); }
};
const mine = async () => (await api('GET', '/api/bookings')).bookings || [];
// Upcoming departures of one package; full ones stay listed (shown as Full).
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
const nationCls = id => (ART[id] ? id.toLowerCase() : '');
// Nation emblem in its coloured medallion (same recipe as the landing's nation cards).
const crest = (id, extra = '') => ART[id] ? `<img class="crest ${id.toLowerCase()}${extra ? ' ' + extra : ''}" src="assets/icons/${id.toLowerCase()}.png" alt="">` : '';
const tagline = p => ART[p.id]?.[0] || p.desc || '';
// Interests such as "nature & cultural sightseeing" from the landing's package data, as search keywords.
const focusOf = p => { try { return (PACKAGE_DATA.find(x => x.nation === p.id) || {}).focus || ''; } catch { return ''; } };
const photo = p => p.img || 'assets/img/home/hero-bg.webp';
const travelers = n => plural(n, 'traveler');
const statusCard = (title, text, href, label) => `<div class="wrap"><div class="card status-card" role="status"><img src="assets/icons/star-blue.png" alt=""><h1>${title}</h1><p>${text}</p><a class="btn btn-gold" href="${href}">${label}</a></div></div>`;

// Sign-in / registration: the landing's hero artwork and its nation crests around one white form card.
const gate = (heading, body) => `<div class="gate"><div class="gate-inner"><div class="gate-grid">
  <div class="gate-copy"><p class="eyebrow">Teyvat Travel Services</p><h1 class="gate-title">Your gateway to <em>the seven nations</em></h1>
    <p class="gate-lead">Seven unique islands. Seven unforgettable journeys. Sign in to keep every booking, passenger record and invoice in one place.</p></div>
  <section class="gate-card" aria-labelledby="gate-h"><p class="kicker">Seven Winds · Travel &amp; Tours</p><h2 class="star-title" id="gate-h"><img src="assets/icons/star-blue.png" alt="">${heading}</h2>${body}</section>
  <div class="gate-band">
    <ul class="gate-facts">
      <li><img src="assets/icons/calendar-gold.png" alt=""><span>Your slots are held the moment you book.</span></li>
      <li><img src="assets/icons/coins-gold.png" alt=""><span>Pay within 3 days — GCash, card or bank transfer.</span></li>
      <li><img src="assets/icons/sparkle-gold.png" alt=""><span>Cancel for free any time before payment.</span></li>
    </ul>
    <div class="gate-nations"><p>The seven nations</p><div class="crest-row">${NATIONS.map(([n, f]) => `<a href="nations/${f}.html"><img class="crest ${f}" src="assets/icons/${f}.png" alt="">${n}</a>`).join('')}</div></div>
  </div>
</div></div></div>`;

// One row of the bookings table (also used on the director side with its own columns).
const list = rows => table(['Reference', 'Package', 'Departure', 'Travelers', 'Status', 'Payment', 'Payment deadline', ''], rows.map(b => [
  `<b>${e(b.id)}</b>`,
  e(pkg(b.pkg).name),
  { html: dayFmt(b.date), value: b.date },
  { html: b.qty, cls: 'num' },
  badge(b.status),
  payBadge(b.paid),
  { html: due(b), value: b.paid === 'Paid' || b.status === 'Cancelled' ? '' : b.due },
  { html: `<span class="row-actions"><a class="btn btn-sm btn-line" href="#invoice/${encodeURIComponent(b.id)}">View invoice</a>${b.status === 'Pending' && b.paid !== 'Paid' ? act('cancel', b.id, 'Cancel') : ''}</span>`, cls: 'act' }
]));

// The next confirmed-or-pending departure, as a hero card.
const tripCard = b => {
  const p = pkg(b.pkg), open = b.paid !== 'Paid' && b.status !== 'Cancelled';
  return `<article class="card trip-card">
  <a class="trip-media" href="#package/${encodeURIComponent(p.id)}" aria-label="View the ${e(p.name)} itinerary"><img src="${e(photo(p))}" alt="${e(p.name)}">${crest(p.id)}</a>
  <div class="trip-body">
    <div class="chips">${chips(b)}</div>
    <h2><a href="#invoice/${encodeURIComponent(b.id)}">${e(p.name)}</a></h2>
    <p class="trip-tag">${e(tagline(p))}</p>
    <dl class="meta">
      <div><dt><img src="assets/icons/calendar-purple.png" alt="">Departs</dt><dd>${dayFmt(b.date)}</dd></div>
      <div><dt><img src="assets/icons/airplane.png" alt="">Travelers</dt><dd>${b.qty}</dd></div>
      <div><dt><img src="assets/icons/focus-purple.png" alt="">Booking</dt><dd>${e(b.id)}</dd></div>
      <div><dt><img src="assets/icons/coins-purple.png" alt="">Fare</dt><dd>${peso(b.price * b.qty)}</dd></div>
    </dl>
    ${open ? `<span class="countdown">Payment due in <b data-due="${e(b.due)}">${left(b.due, true)}</b></span>` : ''}
    <div class="trip-actions">${open ? `<a class="btn btn-gold" href="#pay/${encodeURIComponent(b.id)}">Pay now</a>` : ''}<a class="btn btn-line" href="#invoice/${encodeURIComponent(b.id)}">View invoice</a></div>
  </div></article>`;
};
// Compact booking row for the dashboard list.
const bookingRow = b => {
  const p = pkg(b.pkg), open = b.paid !== 'Paid' && b.status !== 'Cancelled';
  return `<li class="booking">
  <img class="b-thumb" src="${e(photo(p))}" alt="" loading="lazy">
  <div class="b-info"><h3 class="b-title"><a href="#invoice/${encodeURIComponent(b.id)}">${e(p.name)}</a></h3>
    <p class="b-meta">${e(b.id)} · Departs ${dayFmt(b.date)} · ${travelers(b.qty)}</p>
    <div class="chips">${chips(b)}</div></div>
  <div class="b-side"><span class="b-amt">${peso(b.price * b.qty)}</span><span class="b-sub">${b.qty} × ${peso(b.price)}</span></div>
  <div class="b-actions"><a class="btn btn-sm btn-line" href="#invoice/${encodeURIComponent(b.id)}">View invoice</a>${open ? `<a class="btn btn-sm btn-navy" href="#pay/${encodeURIComponent(b.id)}">Pay now</a>` : ''}${b.status === 'Pending' && b.paid !== 'Paid' ? act('cancel', b.id, 'Cancel') : ''}</div>
</li>`;
};
const tour = p => `<a class="tour ${nationCls(p.id)}" href="#package/${encodeURIComponent(p.id)}"><img class="photo" src="${e(photo(p))}" alt="" loading="lazy"><div class="tour-label">${crest(p.id)}<h3>${e(p.name)}</h3><p>${e(tagline(p))}</p><span class="price">${peso(p.price)} · ${plural(p.days, 'day')}</span><span class="go">View itinerary <img src="assets/icons/arrow-right.png" alt=""></span></div></a>`;
// Booking form sidebar: package, departure and a running total. The closing note
// changes on the payment screen, where money is due now.
const summary = (p, dep, b = null, note = 'No payment is taken now. You pay from the invoice within 3 days.') => `<aside class="card summary"><img src="${e(photo(p))}" alt="" loading="lazy"><div class="summary-body"><h2>${e(p.name)}</h2><p class="tag">${e(tagline(p))}</p>
  <ul class="sum-list"><li>Departs<b>${dayFmt(dep.date)}</b></li><li>Length<b>${plural(p.days, 'day')}</b></li><li>Price per person<b>${peso(b ? b.price : p.price)}</b></li><li>Travelers<b>${b ? b.qty : `<span id="sum-qty">1</span>`}</b></li></ul>
  <p class="sum-total"><span>${b ? 'Total due' : 'Estimate total'}</span><b id="sum-total">${peso((b ? b.price : p.price) * (b ? b.qty : 1))}</b></p>
  <p class="side-note">${e(note)}</p></div></aside>`;

const views = {
  login: () => gate('Welcome back', `<p class="gate-sub">Sign in to manage your bookings, passengers, invoices and payments.</p>
    <form id="f" novalidate>${fields([['email', 'Email address', 'email', '', 'you@example.com'], ['password', 'Password', 'password']])}
    <div class="row-between"><label class="chk"><input type="checkbox" name="remember">Remember me</label><button type="button" class="link" id="forgot">Forgot password?</button></div>
    <button type="submit" class="btn btn-gold btn-lg btn-block">Sign in</button></form>
    <p class="switch">New to Seven Winds? <a class="link" href="#register">Create an account</a></p>
    <p class="fineprint">Demo portal: bookings are saved to your account, but payments are simulated and no real charge is ever made.</p>`),
  register: () => gate('Join Seven Winds', `<p class="gate-sub">Book trips in minutes. Your password needs at least 8 characters.</p>
    <form id="f" novalidate><div class="fld-two">${fields([['name', 'Full name', 'text', '', 'Juan dela Cruz'], ['phone', 'Mobile number', 'tel', '+63', '', '+639171234567']])}</div>${fields([['email', 'Email address', 'email', '', 'you@example.com']])}<div class="fld-two">${fields([['password', 'Password', 'password'], ['confirm', 'Confirm password', 'password']])}</div>
    <button type="submit" class="btn btn-gold btn-lg btn-block">Create account</button></form>
    <p class="switch">Already have an account? <a class="link" href="#login">Sign in</a></p>
    <p class="fineprint">Demo portal: bookings are saved to your account, but payments are simulated and no real charge is ever made.</p>`),

  async dashboard() {
    const b = await mine();
    const live = b.filter(x => x.status !== 'Cancelled');
    const ahead = live.filter(x => x.date >= later(0));
    const next = ahead.slice().sort((x, y) => x.date.localeCompare(y.date))[0];
    const unpaid = live.filter(x => x.paid !== 'Paid');
    const earliest = unpaid.slice().sort((x, y) => x.due.localeCompare(y.due))[0];
    const dueSum = unpaid.reduce((s, x) => s + x.price * x.qty, 0);
    const active = _packages.filter(p => p.active);
    const booked = new Set(b.map(x => x.pkg));
    const fresh = active.filter(p => !booked.has(p.id)).slice(0, 4);
    const picks = fresh.length ? fresh : active.slice(0, 4);
    const who = me?.name || me?.email || '';
    const sub = next
      ? `${e(pkg(next.pkg).name)} departs on ${dayFmt(next.date)} — ${plural(ahead.length, 'upcoming trip')} on your calendar.`
      : live.length ? 'No departures ahead at the moment. Book another nation to keep planning.'
      : 'No bookings yet. Pick a nation and your slots are held the moment you book.';
    const tiles = [['calendar-purple', ahead.length, 'Trips ahead'], ['coins-purple', unpaid.length, 'Awaiting payment'], ['focus-purple', b.filter(x => x.status === 'Confirmed').length, 'Confirmed bookings'], ['star-blue', b.length, 'All bookings']]
      .map(([ic, n, l]) => `<div class="tile"><span class="tile-ic"><img src="assets/icons/${ic}.png" alt=""></span><div><b>${n}</b><span>${l}</span></div></div>`).join('');
    const duePanel = unpaid.length
      ? `<aside class="panel due-panel"><p class="kicker cream">Payment due</p><p class="pnl-big">${peso(dueSum)}</p><p class="pnl-sub">Across ${plural(unpaid.length, 'booking')}. The earliest window closes in <b data-due="${e(earliest.due)}">${left(earliest.due, true)}</b>.</p><a class="btn btn-gold" href="#pay/${encodeURIComponent(earliest.id)}">Pay now</a></aside>`
      : `<aside class="panel due-panel"><p class="kicker cream">Payments</p><p class="pnl-clear"><img src="assets/icons/coins-gold.png" alt="">Nothing to pay. Every booking is settled or closed.</p></aside>`;
    return wrap(`
  <header class="page-head">
    <div><p class="kicker">Customer account</p><h1>Welcome back, ${e(first(who))}</h1><p class="page-sub">${sub}</p></div>
    <div class="account-chip"><span class="avatar" aria-hidden="true">${e(initials(who))}</span><div><b>${e(who)}</b><span>${e(me?.email)}</span></div></div>
  </header>
  <div class="tiles">${tiles}</div>
  <section class="section" aria-labelledby="next-h"><div class="section-head"><h2 class="star-title" id="next-h"><img src="assets/icons/star-blue.png" alt="">Next trip</h2>${next ? `<a class="more" href="#invoice/${encodeURIComponent(next.id)}">View invoice</a>` : ''}</div>
    ${next ? tripCard(next) : `<div class="card">${emptyState('No upcoming trip yet', 'Pick one of the seven nations below — your slots are held the moment you book.', '<a class="btn btn-gold" href="#packages">Browse tour packages</a>')}</div>`}</section>
  <div class="dash-grid">
    <section class="section" aria-labelledby="book-h"><div class="section-head"><h2 class="star-title" id="book-h"><img src="assets/icons/star-blue.png" alt="">Your bookings</h2><a class="more" href="#bookings">View all</a></div>
      ${b.length ? `<ul class="booking-list">${b.slice().sort((x, y) => x.date.localeCompare(y.date)).slice(0, 5).map(bookingRow).join('')}</ul>` : `<div class="card">${emptyState('No bookings yet', 'Every tour you book will be listed here with its invoice and payment window.', '<a class="btn btn-gold" href="#packages">Browse tour packages</a>')}</div>`}</section>
    <div class="dash-side">${duePanel}
      <aside class="card panel-body"><h2 class="star-title sm"><img src="assets/icons/star-blue.png" alt="">Your account</h2>
        <ul class="help-list">
          <li><a href="#passengers"><img src="assets/icons/faq-bullet.png" alt="">Passenger records</a><span>Keep names and birth dates ready for your next booking.</span></li>
          <li><a href="index.html#faq"><img src="assets/icons/faq-bullet.png" alt="">Frequently asked questions</a><span>Payment windows, cancellation and what each tour includes.</span></li>
          <li><a href="index.html#contact"><img src="assets/icons/faq-bullet.png" alt="">Contact the office</a><span>The agency answers inquiries through the public site.</span></li>
        </ul></aside></div>
  </div>
  ${picks.length ? `<section class="section"><div class="section-head"><h2 class="star-title"><img src="assets/icons/star-blue.png" alt="">${fresh.length ? 'Nations you haven’t booked yet' : 'Book a return trip'}</h2><a class="more" href="#packages">All tour packages</a></div><div class="tour-grid">${picks.map(tour).join('')}</div></section>` : ''}`);
  },

  async packages() {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    // The landing's "focus" phrase often repeats the description's closing words; add it only when new.
    const focusNote = p => { const f = focusOf(p); return f && !p.desc.toLowerCase().includes(f.toLowerCase()) ? ` ${e(f)}.` : ''; };
    const cards = await Promise.all(_packages.filter(p => p.active).map(async p => {
      const d = (await openDeps(p.id)).slice().sort((x, y) => x.date.localeCompare(y.date))[0];
      return `<a class="pkg-card ${nationCls(p.id)}" data-row data-price="${p.price}" href="#package/${encodeURIComponent(p.id)}">
      <span class="pkg-media"><img src="${e(photo(p))}" alt="${e(p.name)}" loading="lazy">${crest(p.id)}</span>
      <span class="pkg-body"><h2>${e(p.name)}</h2><span class="pkg-tag">${e(tagline(p))}</span><span class="pkg-desc">${e(p.desc)}${focusNote(p)}</span>
        <span class="pkg-meta"><span><img src="assets/icons/calendar-purple.png" alt="">${plural(p.days, 'day')} · ${p.days - 1} nights</span><span><img src="assets/icons/airplane.png" alt="">${d ? `Next departure ${dayFmt(d.date)} · ${plural(d.slots, 'slot')} left` : 'No upcoming departures'}</span></span>
        <span class="pkg-foot"><span class="pkg-price">${peso(p.price)}<small>per person</small></span><span class="go">View itinerary <img src="assets/icons/arrow-right.png" alt=""></span></span></span></a>`;
    }));
    return wrap(`
  <header class="page-head"><div><p class="kicker">Tour packages</p><h1>Seven unique islands. Seven unforgettable journeys.</h1><p class="page-sub">Three to six days in each nation, priced per person, with accommodation, guided visits and local transfers included.</p></div></header>
  <div class="filters noprint" role="search" aria-label="Filter tour packages">
    <label class="f-field grow"><span>Search</span><input type="search" data-q placeholder="Nation or interest, e.g. nature" aria-label="Search tour packages"></label>
    <label class="f-field"><span>Length</span><select data-q aria-label="Tour length"><option value="">Any length</option>${[3, 4, 5, 6].map(n => `<option value="${n}">${plural(n, 'day')}</option>`).join('')}</select></label>
    <label class="f-field"><span>Budget</span><select data-max aria-label="Budget"><option value="">Any budget</option>${[14000, 16000, 18000, 20000].map(n => `<option value="${n}">Up to ${peso(n)}</option>`).join('')}</select></label>
    <div class="f-actions"><button type="button" class="btn btn-ghost btn-sm" data-clear>Clear filters</button></div>
  </div>
  ${statusPill('tour packages')}
  <div class="pkg-grid">${cards.join('')}</div>
  <p class="filter-no-results" data-filter-empty hidden>No tours match your current filters. Try changing or clearing them.</p>`);
  },

  async package(id) {
    await loadPackages();  // always refetch: cached lists went stale after create/edit/delete
    const p = pkg(id), stops = String(p.stops || '').split(', ');
    const deps = await openDeps(id);
    const days = Array.from({ length: p.days }, (_, i) => {
      const art = ART[id]?.[i + 1], stop = stops[i] || (i === p.days - 1 ? 'Departure' : 'Free day');
      return art
        ? `<li class="stop"><img src="assets/img/${art}" alt="${e(stop)}" loading="lazy"><div class="stop-cap"><span class="n">Day ${i + 1}</span><h3>${e(stop)}</h3></div></li>`
        : `<li class="stop rest"><img src="assets/icons/star-white.png" alt=""><div class="stop-cap"><span class="n">Day ${i + 1}</span><h3>${e(stop)}</h3></div></li>`;
    }).join('');
    return wrap(`
  <header class="banner"><img class="bg" src="${e(photo(p))}" alt="">${crest(p.id)}<h1>${e(p.name)}</h1><p class="tag">${e(tagline(p))}</p>
    <div class="facts"><span class="fact"><img src="assets/icons/calendar-gold.png" alt="">${plural(p.days, 'day')} · ${p.days - 1} nights</span><span class="fact"><img src="assets/icons/coins-gold.png" alt="">${peso(p.price)} per person</span><span class="fact"><img src="assets/icons/sparkle-gold.png" alt="">${stops[0] ? plural(stops.length, 'guided stop') : 'Itinerary by the Director'}</span></div>
    <button type="button" class="btn btn-gold" data-a="dates">See departures</button></header>
  <div class="detail-grid">
    <div class="prose">
      <h2 class="star-title"><img src="assets/icons/star-blue.png" alt="">About this tour</h2><p>${e(p.desc)}</p>
      <h2 class="star-title"><img src="assets/icons/star-blue.png" alt="">Itinerary, day by day</h2><ol class="stops">${days}</ol>
      <div class="incl">
        <section><h3>Included</h3><ul><li>Accommodation for the nights listed</li><li>Guided visits to the featured stops</li><li>Local transfers between stops</li><li>Itinerary planning by the Director</li></ul></section>
        <section class="no"><h3>Not included</h3><ul><li>Travel to your starting point</li><li>Meals and personal expenses not listed in the itinerary</li><li>Optional add-ons and upgrades</li><li>Pass or permit fees, where required</li></ul></section>
      </div>
    </div>
    <aside class="pkg-side"><div class="panel"><p class="kicker cream">Departures</p><p class="panel-price"><b>${peso(p.price)}</b> per person</p>
      <ul class="deps" id="dates">${deps.length ? deps.map(d => `<li><span><span class="dep-date">${dayFmt(d.date)}</span><span class="dep-sub">${d.slots ? plural(d.slots, 'slot') + ' left' : 'Fully booked'}</span></span>${d.slots ? `<a class="btn btn-gold btn-sm" href="#book/${encodeURIComponent(d.id)}">Book</a>` : badge('Full')}</li>`).join('') : '<li class="empty">No upcoming departures for this tour at the moment.</li>'}</ul>
      <p class="side-note">The price covers the core package. Your slots are held the moment you book; pay within 3 days.</p></div></aside>
  </div>`);
  },

  async book(id) {
    const d = await api('GET', `/api/departures/${encodeURIComponent(id)}`).catch(() => null);
    const p = d ? pkg(d.departure.pkg) : null;
    if (!d?.departure?.slots) return statusCard('Departure unavailable', 'This departure has no slots left or no longer exists.', '#packages', 'Back to tour packages');
    const dep = d.departure;
    // Stash the fetched departure so the price estimate below needs no second fetch.
    window.currentDep = dep;
    return wrap(`
  <header class="page-head"><div><p class="kicker">Booking</p><h1>Who’s traveling?</h1><p class="page-sub">${e(p.name)} · departs ${dayFmt(dep.date)} · ${plural(dep.slots, 'slot')} left. An invoice reference is issued when you confirm.</p></div></header>
  <div class="book-grid">
    <form id="f" class="card form-card" novalidate>
      <h2>Traveler details</h2><p class="form-intro">Names should match the ID or passport used for travel.</p>
      <label class="fld"><span class="lbl">Number of travelers</span><span class="ctl"><select name="qty">${Array.from({ length: Math.min(dep.slots, 20) }, (_, i) => `<option value="${i + 1}">${i + 1}</option>`).join('')}</select></span><span class="err"></span></label>
      <div id="pax"></div>
      <h2 id="total" class="total-line" aria-live="polite"><span class="tl-label">Estimated total</span><b></b></h2>
      <div class="form-foot"><button type="submit" class="btn btn-gold btn-lg">Review booking</button><a class="btn btn-line" href="#package/${encodeURIComponent(p.id)}">Back to itinerary</a></div>
    </form>
    ${summary(p, dep)}
  </div>`);
  },

  async bookings() {
    const b = await mine();
    return wrap(`
  <header class="page-head"><div><p class="kicker">Customer account</p><h1>My bookings</h1><p class="page-sub">Every tour you have booked. Open an invoice to pay, review passengers or cancel before payment.</p></div><a class="btn btn-gold" href="#packages">Book a tour</a></header>
  ${tools(['Pending', 'Confirmed', 'Cancelled'], 'Search reference or package')}${statusPill('bookings')}
  ${b.length ? `<div class="card table-card">${list(b)}</div>` : `<div class="card">${emptyState('No bookings yet', 'Your tours will be listed here once you book one.', '<a class="btn btn-gold" href="#packages">Browse tour packages</a>')}</div>`}
  ${b.length ? noMatch('No bookings match your search.') : ''}`);
  },

  async passengers() {
    const b = await mine();
    const allPax = [];
    for (const bk of b) {
      const pax = (await api('GET', `/api/bookings/${bk.id}/passengers`)).passengers || [];
      allPax.push(...pax.map(p => ({ ...p, ref: bk.id, pkgName: pkg(bk.pkg).name })));
    }
    const open = b.filter(x => x.status !== 'Cancelled' && x.paid !== 'Paid');
    return wrap(`
  <header class="page-head"><div><p class="kicker">Customer account</p><h1>Passenger records</h1><p class="page-sub">Everyone traveling on your bookings. Add or remove passengers any time before payment.</p></div></header>
  ${tools([], 'Search name or booking')}${statusPill('passengers')}
  ${allPax.length ? `<div class="card table-card">${table(['Name', 'Birth date', 'Booking', ''], allPax.map(p => [`<b>${e(p.name)}</b>`, dateFmt(p.birth), `<a class="link" href="#invoice/${encodeURIComponent(p.bid)}">${e(p.bid)}</a><span class="td-sub">${e(p.pkgName)}</span>`, { html: act('pedit', p.id, 'Edit') + act('pdel', p.id, 'Remove', 'btn-line danger'), cls: 'act' }]))}</div>` : `<div class="card">${emptyState('No passenger records', 'Passengers are added when you book a tour.', open.length ? '' : '<a class="btn btn-gold" href="#packages">Browse tour packages</a>')}</div>`}
  ${allPax.length ? noMatch('No passengers match your search.') : ''}
  <section class="card panel-body add-card"><h2 class="star-title sm"><img src="assets/icons/star-blue.png" alt="">Add a passenger</h2>
    ${open.length ? `<p class="page-sub">Choose the booking this traveler joins. A booking takes new passengers only while slots are still available.</p><div class="page-tools">${open.map(x => act('padd', x.id, 'Add to ' + x.id, 'btn-navy')).join('')}</div>` : '<p class="page-sub">Passengers can be added to a booking while it is pending and unpaid. Once a booking is paid or cancelled, its passenger list is closed.</p>'}</section>`);
  },

  async invoice(id) {
    const r = await api('GET', `/api/bookings/${encodeURIComponent(id)}`).catch(() => null);
    if (!r?.booking) return statusCard('Booking not found', 'This reference does not exist or belongs to another account.', '#bookings', 'Back to bookings');
    const p = pkg(r.booking.pkg);
    return wrap(`<header class="page-head"><div><p class="kicker">Customer account</p><h1>Invoice ${e(r.booking.id)}</h1><p class="page-sub">${e(p.name)} · departs ${dayFmt(r.booking.date)} · ${travelers(r.booking.qty)}. <a class="link" href="#bookings">Back to bookings</a></p></div></header>${await invoiceBody(r.booking)}`);
  },

  async pay(id) {
    // Demo payment screen. The server takes the amount from the booking.
    const r = await api('GET', `/api/bookings/${encodeURIComponent(id)}`).catch(() => null);
    if (!r?.booking) return statusCard('Booking not found', 'This reference does not exist or belongs to another account.', '#bookings', 'Back to bookings');
    const b = r.booking;
    if (b.paid === 'Paid') return statusCard('Already paid', 'This booking is already paid.', '#invoice/' + encodeURIComponent(b.id), 'Back to invoice');
    if (b.status === 'Cancelled') return statusCard('Cannot pay', 'This booking has been cancelled.', '#invoice/' + encodeURIComponent(b.id), 'Back to invoice');
    if (left(b.due) === 'Deadline passed') return statusCard('Deadline passed', 'The payment window for this booking has closed. Book again or contact us.', '#packages', 'Browse tour packages');
    const radio = (name, value, checked) => `<label class="radio-card"><input type="radio" name="${name}" value="${value}"${checked ? ' checked' : ''}>${value}</label>`;
    const p = pkg(b.pkg);
    return wrap(`
  <header class="page-head"><div><p class="kicker">Payment</p><h1>Pay booking ${e(b.id)}</h1><p class="page-sub">${e(p.name)} · departs ${dayFmt(b.date)} · ${travelers(b.qty)}. Payment on this site is simulated; no real charge is made.</p></div></header>
  <div class="book-grid">
    <form id="f" class="card form-card" novalidate>
      <p class="demo-note"><img src="assets/icons/sparkle-purple.png" alt=""><span><strong>Demo payment. No real charge.</strong> No card numbers, account numbers, PINs or OTPs are requested.</span></p>
      <div class="pay-block"><h2>Payment method</h2><p>Choose how you would pay.</p><div class="radio-set">${radio('method', 'GCash', true)}${radio('method', 'Card')}${radio('method', 'Bank transfer')}</div></div>
      <div class="pay-block"><h2>Simulated result</h2><p>This demo lets you rehearse both outcomes.</p><div class="radio-set">${radio('result', 'Success', true)}${radio('result', 'Failed')}</div></div>
      <h2 class="total-line"><span class="tl-label">Amount due</span>${b.qty > 1 ? `<span class="tl-calc">${travelers(b.qty)} × ${peso(b.price)}</span>` : ''}<b>${peso(b.price * b.qty)}</b></h2>
      <div class="form-foot"><button type="submit" class="btn btn-gold btn-lg">Pay now</button><a class="btn btn-line" href="#invoice/${encodeURIComponent(b.id)}">Back to invoice</a></div>
    </form>
    ${summary(p, { date: b.date }, b, 'This is a simulated payment. No real money leaves your account.')}
  </div>`);
  }
};

const TITLES = { login: 'Sign in', register: 'Create account', dashboard: 'Dashboard', packages: 'Tour packages', book: 'Book a tour', bookings: 'My bookings', passengers: 'Passenger records', invoice: '', pay: 'Payment' };
const NAV = [['dashboard', 'Dashboard'], ['packages', 'Tour packages', ['package', 'book', 'pay']], ['bookings', 'My bookings', ['invoice']], ['passengers', 'Passengers']];
let seq = 0, shownHash;

async function render() {
  let [page, arg] = location.hash.slice(1).split('/');
  try { [page, arg] = decodeURIComponent(location.hash.slice(1)).split('/'); } catch {} // malformed % sequences fall back to the raw hash
  if (!views[page]) page = 'dashboard';
  const auth = page === 'login' || page === 'register';
  if (!me && !auth) { location.replace('#login'); return; }
  if (me && auth) { location.replace('#dashboard'); return; }
  const turn = ++seq;  // a newer navigation wins; a slow stale fetch must not overwrite it
  document.body.dataset.page = page;
  if (location.hash !== shownHash) { scrollTo(0, 0); shownHash = location.hash; }
  setTitle(page === 'package' ? pkg(arg).name : page === 'invoice' ? `Invoice ${arg}` : TITLES[page]);
  renderNav(auth || !me ? guestNav(page) : siteNav(NAV, page));
  $('#view').innerHTML = loading();
  try {
    const out = await views[page](arg);
    if (turn !== seq) return;
    if (out !== undefined) $('#view').innerHTML = out;
  } catch (err) {
    if (turn !== seq) return;
    $('#view').innerHTML = errorState(err.message);
    if (err.status === 401) { me = null; location.replace('#login'); return; }
  }
  applyFilters();
  if ($('#forgot')) $('#forgot').onclick = () => notice('Password reset is not available. Contact us to reset your password.');
  const f = $('#f');
  if (!f) return;
  if (page === 'book') {
    // Show per-traveler name/birth fields + running total (estimate only; the
    // server computes the final price).
    const draw = () => {
      const sel = f.elements.qty, pax = document.getElementById('pax'), total = document.getElementById('total');
      if (!sel || !pax || !total) return;  // the user navigated away mid-fetch
      const n = +sel.value;
      pax.innerHTML = Array.from({ length: n }, (_, i) => `<div class="pax-set"><h3><img src="assets/icons/focus-purple.png" alt="">Traveler ${i + 1}</h3><div class="pax-grid">${fields([['name' + i, 'Full name'], ['birth' + i, 'Birth date', 'date']])}</div></div>`).join('');
      const price = pkg(window.currentDep?.pkg).price;
      total.innerHTML = `<span class="tl-label">Estimated total</span>${n > 1 ? `<span class="tl-calc">${plural(n, 'traveler')} × ${peso(price)}</span>` : ''}<b>${peso(n * price)}</b>`;  /* one traveler: the sum would only repeat the amount */
      const sq = document.getElementById('sum-qty'), st = document.getElementById('sum-total');
      if (sq) sq.textContent = n;
      if (st) st.textContent = peso(n * price);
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
        const dp = pkg(window.currentDep?.pkg);
        modal('Confirm booking', `<p class="modal-intro">${e(dp.name)} · ${dayFmt(window.currentDep?.date)} · ${travelers(qty)} · about ${peso(qty * dp.price)}. No payment is taken now; you pay from the invoice.</p>`, async () => {
          const r = await api('POST', '/api/bookings', { departure_id: +arg, passengers: pax });
          location.hash = 'invoice/' + r.booking.id;
        }, 'Confirm booking');
      }
    } catch (err) {
      if (err.fields) Object.entries(err.fields).forEach(([k, msg]) => fieldError(f.elements[k], msg));
      else notice(err.message);
    } finally {
      btn.disabled = false; btn.textContent = page === 'pay' ? 'Pay now' : page === 'login' ? 'Sign in' : page === 'register' ? 'Create account' : 'Review booking';
    }
  };
}
(async () => { await bootAuth(); try { await loadPackages(); } catch {} addEventListener('hashchange', render); await render(); })();
