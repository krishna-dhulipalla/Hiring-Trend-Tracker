'use strict';
const $ = (id) => document.getElementById(id);
const esc = (x) =>
  String(x ?? '').replace(
    /[&<>"']/g,
    (c) =>
      ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;',
      })[c],
  );
const number = (n) => (n == null ? '—' : n.toLocaleString('en-US'));
const signed = (n) => (n == null ? '—' : (n > 0 ? '+' : '') + number(n));
const shortDate = (d) =>
  d
    ? new Date(d.slice(0, 10) + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
    : '—';
const localTime = (d) =>
  d
    ? new Date(d).toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      })
    : '—';
const taskNames = {
  jobs: 'Scan jobs',
  all: 'Scan jobs and news',
  news: 'Refresh news',
  signals: 'Recalculate signals',
  report: 'Generate report',
};
const platforms = {
  greenhouse: 'Greenhouse',
  lever: 'Lever',
  ashby: 'Ashby',
  smartrecruiters: 'SmartRecruiters',
  workday: 'Workday',
};
const pages = {
  overview: ['Overview', 'grid', 'US engineering, data and AI roles'],
  roles: ['Open roles', 'case', 'Browse the latest successful scan from each active board'],
  companies: ['Companies', 'building', 'Manage your watchlist and job boards'],
  schedule: ['Schedule', 'clock', 'Run scripts automatically in your local time zone'],
  runs: ['Run history', 'list', 'Inspect results and errors from manual and scheduled runs'],
  storage: ['Storage', 'disk', 'Local database, imports and backups'],
};
const paths = {
  grid: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  case: 'M3 7h18v13H3z M9 7V4h6v3 M3 12q9 4 18 0 M12 13v3',
  building: 'M2 21h20 M5 21V3h10v18 M15 9h5v12 M8 7h1m2 0h1M8 11h1m2 0h1M8 15h1m2 0h1M10 21v-3',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 7v5l3 2',
  list: 'M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5',
  disk: 'M4 6a8 3 0 1 1 16 0 8 3 0 1 1-16 0v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0',
  plus: 'M12 5v14M5 12h14',
  play: 'M6 4v16l14-8z',
  down: 'M6 9l6 6 6-6',
  upRight: 'M5 19 19 5M6 5h13v13',
  downRight: 'M5 5l14 14M6 19h13V6',
  star: 'M12 2l3 6.4 7 1-5 5 1.2 7L12 18l-6.2 3.4L7 14.4l-5-5 7-1z',
  edit: 'M4 16 16 4a2.8 2.8 0 0 1 4 4L8 20l-5 1zM14 6l4 4',
  x: 'M6 6l12 12M6 18 18 6',
  stop: 'M5 5h14v14H5z',
  folder: 'M3 5h6l2 2h10v13H3zM3 10h18',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  pulse: 'M2 12h5l3-8 4 16 3-8h5',
};
const icon = (name) =>
  '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="' + paths[name] + '"/></svg>';
const btn = (action, text, value = '', cls = 'ghost', title = '') =>
  `<button type="button" class="${cls}" data-action="${action}" data-value="${esc(value)}"
    ${title ? 'title="' + esc(title) + '" aria-label="' + esc(title) + '"' : ''}>${text}</button>`;
const options = (map, selected) =>
  Object.entries(map)
    .map(
      ([key, label]) =>
        `<option value="${esc(key)}" ${selected === key ? 'selected' : ''}>${esc(label)}</option>`,
    )
    .join('');
const empty = (title, text = '') => `<div class="empty"><h3>${esc(title)}</h3><p>${esc(text)}</p></div>`;
const metric = (
  title,
  value,
  pict,
  cls = '',
) => `<div class="stat"><div class="row">${icon(pict)}${esc(title)}</div>
  <strong class="${cls}">${esc(value)}</strong></div>`;
const pill = (text) => {
  const tone =
    {
      Booming: 'good',
      Active: 'good',
      success: 'good',
      Freezing: 'bad',
      failed: 'bad',
      interrupted: 'bad',
      Volatile: 'mid',
      partial: 'mid',
      running: 'busy',
      Collecting: 'busy',
    }[text] || '';
  return `<span class="pill ${tone}">${esc(text[0].toUpperCase() + text.slice(1))}</span>`;
};
const avatar = (c) => {
  const words = c.name.split(/\s+/);
  const initials = (words.length > 1 ? words[0][0] + words[1][0] : c.name.slice(0, 2)).toUpperCase();
  return `<span class="avatar a${[...c.slug].reduce((n, k) => n + k.charCodeAt(0), 0) % 6}">${esc(initials)}</span>`;
};
let page = 'overview',
  days = 7,
  data,
  bySlug = {},
  runs = [],
  schedule,
  openRoles = [],
  query = '',
  filter = '',
  offset = 0;
let toastTimer,
  refreshing = false,
  starting = false,
  revision = 0;
const size = 15;

async function api(action, arguments_ = {}) {
  const r = await window.pywebview.api.call(action, arguments_);
  if (r.error) throw Error(r.error);
  return r.data;
}

function notify(message) {
  if ($('modal').open && $('dialogError')) {
    $('dialogError').textContent = message;
    return;
  }
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => ($('toast').hidden = true), 5500);
}

function modal(title, body, wide = false) {
  const d = $('modal');
  d.className = wide ? 'wide' : '';
  d.innerHTML = `<div class="spread dialogHead"><h2 id="dialogTitle">${esc(title)}</h2>
    ${btn('close', icon('x'), '', 'ghost', 'Close')}</div>${body}<p class="red" id="dialogError" role="alert"></p>`;
  if (!d.open) d.showModal();
}

function navigation() {
  $('nav').innerHTML = Object.entries(pages)
    .map(
      ([id, [title, pict]], i) =>
        (i === 0
          ? '<div class="kicker">Workspace</div>'
          : i === 3
            ? '<div class="kicker">Automation</div>'
            : '') + btn('nav', icon(pict) + title, id, page === id ? 'active' : ''),
    )
    .join('');
  const active = schedule.enabled && schedule.registered;
  $('foot').innerHTML = btn(
    'nav',
    `<i class="dot ${active ? 'on' : ''}"></i><div>
    ${active ? 'Next scheduled run' : schedule.enabled ? 'Check schedule' : 'Schedule off'}
    <small>${active ? localTime(schedule.next_run) : 'Manage schedule'}</small></div>`,
    'schedule',
    '',
  );
  $('title').textContent = pages[page][0];
  $('caption').textContent =
    pages[page][2] + (page === 'overview' && data.end ? ' · Through ' + data.end + ' UTC' : '');
}

function live() {
  const r = runs[0],
    busy = r?.status === 'running';
  $('run').disabled = $('more').disabled = busy || starting;
  $('run').innerHTML = icon('play') + (busy ? 'Running…' : starting ? 'Starting…' : 'Run scan');
  $('live').innerHTML = busy
    ? `<div class="panel pad">
    <div class="spread"><b>${taskNames[r.task]} ${r.total ? ' · ' + r.completed + ' of ' + r.total : ''}</b>
    ${r.cancel ? 'Stopping after the current step…' : btn('stop', icon('stop') + ' Stop', r.id, 'link')}</div>
    <progress ${r.total ? 'value="' + r.completed + '" max="' + r.total + '"' : ''}></progress>
    <small>${esc(r.message)}</small></div>`
    : r && ['partial', 'failed', 'interrupted'].includes(r.status) && page === 'overview'
      ? `<div class="warning spread"><span>${esc(taskNames[r.task])} · ${esc(r.status)} · ${esc(r.message)}</span>
        ${btn('log', 'View details', r.id, 'plain')}</div>`
      : '';
}

function chart() {
  const el = $('chart');
  if (!el || !data.history.length) return;
  const w = Math.max(550, el.clientWidth - 40),
    left = 42,
    unit = (w - left - 6) / days;
  const limit = Math.max(1, ...data.history.flatMap((d) => [d.added, d.removed]));
  const height = 70,
    mid = 91,
    bw = Math.min(36, unit * 0.52);
  let svg = '';
  for (const [v, y] of [
    [limit, mid - height],
    [0, mid],
    [-limit, mid + height],
  ]) {
    svg += `<path d="M${left} ${y}H${w - 6}" stroke="${v ? '#e2e8eb' : '#cbd6da'}" stroke-dasharray="${v ? '4 4' : '0'}"/>
      <text x="${left - 9}" y="${y + 4}" text-anchor="end">${number(v)}</text>`;
  }
  for (let i = 0; i < days; i++) {
    const date = new Date(Date.parse(data.start) + i * 86400000).toISOString().slice(0, 10);
    const d = data.history.find((d) => d.date === date),
      x = left + unit * (i + 0.5);
    if (i % (days === 30 ? 5 : days === 14 && unit < 55 ? 2 : 1) === 0 || (days === 30 && i === 29))
      svg += `<text x="${x}" y="183" text-anchor="middle">${shortDate(date)}</text>`;
    const tooltip = d
      ? `+${number(d.added)} opened, −${number(d.removed)} closed · ${d.boards} boards`
      : 'No comparable scans';
    svg += `<g class="bar"><title>${date} · ${tooltip}</title><rect x="${x - unit / 2}" width="${unit}" y="6" height="165" fill="transparent"/>`;
    if (d) {
      for (const [n, positive] of [
        [d.added, true],
        [d.removed, false],
      ]) {
        const h = n ? Math.max(2, (n / limit) * height) : 0;
        svg += `<rect x="${x - bw / 2}" y="${positive ? mid - h - 1 : mid + 1}" width="${bw}" height="${h}" rx="3"
          fill="${positive ? '#109573' : '#ed9b69'}"/>`;
      }
    } else svg += `<circle cx="${x}" cy="${mid}" r="3" fill="#bfccd2"/>`;
    svg += '</g>';
  }
  el.innerHTML = `<svg viewBox="0 0 ${w} 194" role="img" aria-label="Daily new and closed roles. Values by day in the accessible table.">${svg}</svg>
    <details class="chartFoot"><summary>Daily totals · ${data.history.length} of ${days} days with comparisons</summary>
    <table><thead><tr><th>Date</th><th>Opened</th><th>Closed</th><th>Boards</th></tr></thead>
    <tbody>${data.history.map((d) => `<tr><td>${d.date}</td><td>${d.added}</td><td>${d.removed}</td><td>${d.boards}</td></tr>`).join('')}</tbody></table></details>`;
}

function overview() {
  const active = data.companies.filter((c) => c.enabled),
    scanned = active.filter((c) => c.day);
  const total = (k) => active.reduce((n, c) => n + (c[k] || 0), 0);
  const stale = scanned.filter((c) => c.day !== data.end).length;
  const hasChanges = data.history.length > 0;
  const summary = `<div class="panel metrics">
    ${metric('Open roles', scanned.length ? number(total('openings')) : '—', 'case')}
    ${metric('New · ' + days + 'd', hasChanges ? number(total('added')) : '—', 'upRight', 'green')}
    ${metric('Closed · ' + days + 'd', hasChanges ? number(total('removed')) : '—', 'downRight', 'red')}
    ${metric('Boards scanned', scanned.length + ' / ' + active.length, 'building')}</div>`;
  const intro = `<div class="panel note"><span class="bigIcon">${icon('pulse')}</span>
    <div><h2>Start with a first scan</h2><p>Check ${active.length} active boards to see open roles. The next day’s scan will show what opened and closed. Moving from an older tracker? Import your database before scanning.</p></div>
    ${btn('nav', 'Import history ' + icon('arrow'), 'storage', 'link')}</div>`;
  return (
    summary +
    (stale
      ? `<div class="warning">${stale} boards use an earlier scan. Open totals include their last known counts.</div>`
      : '') +
    (scanned.length
      ? `<div class="panel"><div class="chartHead"><h2>Hiring activity</h2>
      <div class="legend"><span><i class="dot"></i>Opened</span><span><i class="dot amber"></i>Closed</span>
      <span><i class="dot gray"></i>No comparison</span></div>
      <div class="tabs">${[7, 14, 30].map((n) => btn('days', n + 'D', n, days === n ? 'active' : '')).join('')}</div></div>
      <div id="chart" class="chart">${hasChanges ? '' : empty('Building your history', 'Your first scan sets a baseline. Changes appear after a scan on another UTC day.')}</div></div>`
      : intro) +
    listing()
  );
}

function listing() {
  const role = page === 'roles',
    overview = page === 'overview';
  const filters = role
    ? {
        '': 'All companies',
        ...Object.fromEntries(data.companies.filter((c) => c.enabled).map((c) => [c.slug, c.name])),
      }
    : overview
      ? { '': 'All companies', star: 'Starred', gain: 'Growing', loss: 'Declining' }
      : { '': 'All boards', star: 'Starred', active: 'Active', paused: 'Paused', ...platforms };
  const title = role ? 'Role explorer' : overview ? 'Company momentum' : 'Tracked companies';
  return `<div class="panel"><div class="toolbar"><h2>${title}</h2><div class="row">
    <input id="search" type="search" value="${esc(query)}" aria-label="Search results" placeholder="${role ? 'Role or location' : 'Find a company'}">
    <select id="filter" aria-label="Filter results">${options(filters, filter)}</select></div></div>
    <div id="listing"></div></div>`;
}

function roleRow(r) {
  const title = r.url ? btn('link', esc(r.title) + ' ' + icon('upRight'), r.url, 'plain') : esc(r.title);
  return `<tr><td>${title}</td><td>${esc(bySlug[r.slug]?.name || r.slug)}</td>
    <td>${esc(r.location || '—')}</td><td class="nowrap">${esc(r.date)}</td></tr>`;
}

function companyRow(c) {
  const star = btn(
    'star',
    icon('star'),
    c.slug,
    'ghost star' + (c.starred ? ' selected' : ''),
    (c.starred ? 'Unstar ' : 'Star ') + c.name,
  );
  const first = `<td><div class="cell">${star}${avatar(c)}<div>${btn('detail', esc(c.name), c.slug, 'plain')}
    <small>${esc(platforms[c.ats] || 'Custom')}</small></div></div></td>`;
  const diff = c.samples ? c.added - c.removed : null;
  const actions =
    page === 'companies'
      ? `<td>${esc(c.ticker || '—')}</td><td>${pill(c.ats === 'meta' ? 'Retired' : c.enabled ? 'Active' : 'Paused')}</td>
    <td>${esc(c.day || 'Never')}</td><td><div class="row">
    ${btn('edit', icon('edit'), c.slug, 'ghost', 'Edit ' + c.name)}
    ${c.ats === 'meta' ? '' : btn('enabled', c.enabled ? 'Pause' : 'Resume', c.slug, 'link')}
    ${c.enabled ? btn('single', icon('play'), c.slug, 'ghost', 'Scan ' + c.name) : ''}</div></td>`
      : `<td class="num">${number(c.openings)}</td><td class="num green">${number(c.added)}</td>
    <td class="num red">${number(c.removed)}</td><td class="num ${diff > 0 ? 'green' : diff < 0 ? 'red' : ''}">${signed(diff)}</td>
    <td>${pill(!c.day ? 'Not scanned' : c.day !== data.end ? 'Stale' : c.signal || 'Collecting')}</td>
    <td>${btn('detail', icon('arrow'), c.slug, 'ghost', 'View ' + c.name)}</td>`;
  return '<tr>' + first + actions + '</tr>';
}

function drawTable() {
  if (!$('listing')) return;
  const roles = page === 'roles',
    overview = page === 'overview';
  const heads = roles
    ? ['Role', 'Company', 'Location', 'Last scan']
    : overview
      ? ['Company', 'Open', 'New', 'Closed', 'Net', 'Momentum · 7d', '']
      : ['Company', 'Ticker', 'Status', 'Last scan', 'Actions'];
  const term = query.trim().toLowerCase();
  const list = roles
    ? openRoles.filter(
        (r) =>
          (!filter || r.slug === filter) &&
          [r.title, r.location, bySlug[r.slug]?.name].join(' ').toLowerCase().includes(term),
      )
    : data.companies
        .filter(
          (c) =>
            (!overview || c.enabled) &&
            [c.name, c.slug, c.ticker, c.ats].join(' ').toLowerCase().includes(term) &&
            (!filter ||
              filter === c.ats ||
              {
                star: c.starred,
                active: c.enabled,
                paused: !c.enabled,
                gain: c.added > c.removed,
                loss: c.added < c.removed,
              }[filter]),
        )
        .sort(
          (a, b) =>
            b.starred - a.starred ||
            (overview
              ? b.added - b.removed - (a.added - a.removed) || (b.openings || 0) - (a.openings || 0)
              : 0),
        );
  if (offset >= list.length) offset = 0;
  $('listing').innerHTML = list.length
    ? `<div class="tableWrap"><table><thead><tr>
    ${heads.map((h, i) => `<th class="${overview && i > 0 && i < 5 ? 'num' : ''}">${h}</th>`).join('')}</tr></thead>
    <tbody>${list
      .slice(offset, offset + size)
      .map(roles ? roleRow : companyRow)
      .join('')}</tbody></table></div>
    <div class="spread pager"><span class="muted">${offset + 1}–${number(Math.min(offset + size, list.length))} of ${number(list.length)}</span>
      <div class="row"><button data-action="prev" ${offset ? '' : 'disabled'}>Previous</button>
      <button data-action="next" ${offset + size < list.length ? '' : 'disabled'}>Next</button></div></div>`
    : empty(
        roles && !openRoles.length ? 'No open roles to display' : 'No results',
        roles && !openRoles.length ? 'Run a job scan to load role details.' : 'Try another search or filter.',
      );
}

function companyForm(c) {
  modal(
    c ? 'Edit company' : 'Add company',
    `<form class="form" id="companyForm">
    <label>Company name<input name="name" required autofocus maxlength="100" placeholder="Acme" value="${esc(c?.name)}"></label>
    ${
      c
        ? `<p class="muted">${esc(platforms[c.ats] || 'Custom')} · ${esc(c.slug)}<br>Board IDs stay fixed to preserve scan history.</p>`
        : `<label>Careers URL or board ID<input name="board" required placeholder="https://jobs.ashbyhq.com/acme" maxlength="300">
      <span>Use the public board on Greenhouse, Lever, Ashby, SmartRecruiters or Workday.</span></label>
      <label>Platform<select name="ats">${options({ auto: 'Detect from URL', ...platforms })}</select>
      <span>For a board ID, select the platform. Workday needs the full careers URL.</span></label>`
    }
    <label>Stock ticker (optional)<input name="ticker" maxlength="15" placeholder="ACME" value="${esc(c?.ticker)}"></label>
    <input type="hidden" name="original" value="${esc(c?.slug)}">
    <div class="action">${btn('close', 'Cancel', '', '')}<button class="primary">${c ? 'Save changes' : 'Add company'}</button></div>
    </form>`,
  );
}

async function detail(slug) {
  const c = bySlug[slug],
    dates = await api('dates', { slug });
  modal(
    c.name,
    `<div class="spread"><div class="row">${avatar(c)}<div><b>${esc(platforms[c.ats] || 'Custom')} · ${esc(c.slug)}</b>
    <small>Last scan · ${esc(c.day || 'Never')}</small></div></div>
    <div class="row">${c.careers_url ? btn('link', 'Careers page ' + icon('upRight'), c.careers_url, 'link') : ''}
    ${c.enabled ? btn('single', icon('play') + ' Scan company', slug, 'primary') : pill('Paused')}</div></div>
    <div class="panel metrics">
      ${metric('Open', number(c.openings), 'case')}
      ${metric('New · ' + days + 'd', number(c.added), 'upRight', 'green')}
      ${metric('Closed · ' + days + 'd', number(c.removed), 'downRight', 'red')}
      ${metric('Median lifespan', c.median_days == null ? '—' : c.median_days + ' days', 'clock')}
    </div><p>${esc(c.mover_reason || 'No weekly signal yet')}${c.timing_hint ? ' · ' + esc(c.timing_hint) : ''}</p>
    ${c.headline_url && c.headline_title ? btn('link', esc(c.headline_title), c.headline_url, 'plain') : ''}
    <div class="toolbar" style="padding-inline:0"><h3>Role activity</h3><div class="row">
    <select id="change" data-slug="${esc(slug)}" aria-label="Change type">
      ${options(dates.length ? { open: 'Open now', added: 'Added', removed: 'Closed', changed: 'Updated' } : { open: 'Open now' })}</select>
    <select id="day" aria-label="Scan date" hidden>${dates.map((d) => '<option>' + esc(d) + '</option>').join('')}</select></div></div>
    <div id="detailRows" style="max-height:36vh;overflow:auto"></div>`,
    true,
  );
  await detailRows();
}

async function detailRows() {
  const change = $('change').value,
    slug = $('change').dataset.slug,
    day = $('day').value;
  $('day').hidden = change === 'open';
  const roles = await api('roles', { slug, change, day });
  if (!$('detailRows') || $('change').value !== change || $('day').value !== day) return;
  $('detailRows').innerHTML = roles.length
    ? `<table><thead><tr><th>Role</th><th>Company</th><th>Location</th><th>Scan date</th></tr></thead>
    <tbody>${roles.map(roleRow).join('')}</tbody></table>`
    : empty(
        'No roles in this view',
        change === 'open' ? 'Scan the board to refresh its details.' : 'Baselines are excluded from changes.',
      );
}

function automation() {
  const s = schedule,
    active = s.enabled && s.registered;
  const parts = s.expression.split(' ');
  const normal = /^\d+ \d+ \* \* (\*|1-5)$/.test(s.expression);
  const kind = normal ? (parts[4] === '*' ? 'daily' : 'weekdays') : 'cron';
  const at = normal ? [parts[1], parts[0]].map((n) => n.padStart(2, '0')).join(':') : '06:30';
  return `<div class="grid">
    <form class="panel pad form" id="scheduleForm">
    <div class="spread"><h2>Recurring run</h2>${pill(active ? 'Active' : 'Paused')}</div>
    <label>Script<select id="task">${options(taskNames, s.task)}</select></label>
    <label>Frequency<select id="frequency">${options({ daily: 'Every day', weekdays: 'Monday to Friday', cron: 'Custom cron' }, kind)}</select></label>
    <label id="atField">Local time<input type="time" id="at" value="${at}"></label>
    <label id="exprField">Cron expression<input id="expr" value="${esc(s.expression)}" maxlength="100" spellcheck="false">
    <span>Minute, hour, day of month, month, day of week</span></label>
    <div id="preview" class="muted"></div>
    <div class="action">${s.enabled ? btn('pause', 'Disable schedule', '', '') : ''}
    <button class="primary" ${s.windows ? '' : 'disabled'}>${active ? 'Save schedule' : 'Enable schedule'}</button></div>
    </form>
    <div class="stack"><div class="panel pad stack"><h2>Next run</h2>
      <h3 class="green">${active ? localTime(s.next_run) : 'No scheduled run'}</h3>
      ${s.enabled && !s.registered ? '<p class="warning">Windows task missing. Enable the schedule again to repair it.</p>' : ''}
      <p class="muted">Windows Task Scheduler checks the schedule every minute while you’re signed in. You can close this window. After sleep, one missed run catches up. Scans never overlap.</p>
      ${s.windows ? '' : '<p class="warning">Scheduling is available in the Windows installation.</p>'}
      <div class="detail"><h3>Examples</h3>
      <p><code>30 6 * * 1-5</code> &nbsp; Weekdays at 6:30 AM</p>
      <p><code>0 */6 * * *</code> &nbsp; Every six hours</p></div>
      <small>Frequent scans can hit provider limits. A daily scan is enough for daily hiring trends.</small>
    </div></div></div>`;
}

function scheduleInput() {
  const freq = $('frequency').value;
  const [h, m] = $('at').value.split(':').map(Number);
  return {
    task: $('task').value,
    expression: freq === 'cron' ? $('expr').value.trim() : `${m} ${h} * * ${freq === 'daily' ? '*' : '1-5'}`,
    enabled: true,
  };
}

async function preview() {
  const cron = $('frequency').value === 'cron';
  $('atField').hidden = cron;
  $('exprField').hidden = !cron;
  const { expression } = scheduleInput();
  const el = $('preview');
  try {
    el.textContent = 'Next with these settings · ' + localTime(await api('preview', { expression }));
  } catch (error) {
    el.textContent = error.message;
  }
}

function runHistory() {
  return `<div class="panel"><div class="toolbar"><h2>Recent runs</h2>
    <div class="row">${btn('folder', icon('folder') + ' Reports', 'reports', '')}${btn('folder', icon('folder') + ' Logs', 'logs', '')}</div></div>
    ${
      runs.length
        ? `<div class="tableWrap"><table><thead><tr><th>Started</th><th>Script</th><th>Status</th><th>Result</th><th></th></tr></thead>
    <tbody>${runs
      .map(
        (r) => `<tr><td class="nowrap">${localTime(r.started.replace(' ', 'T') + 'Z')}</td>
    <td><b>${esc(taskNames[r.task])}</b><small>${esc(r.origin)}</small></td>
    <td>${pill(r.status)}</td><td>${esc(r.message)}</td>
    <td>${btn('log', 'Details', r.id, 'link')}</td></tr>`,
      )
      .join('')}</tbody></table></div>`
        : empty(
            'No runs yet',
            'Use Run scan to check all active boards or choose another script from the arrow menu.',
          )
    }</div>`;
}

async function showLog(id) {
  const r = runs.find((r) => r.id === id);
  const log = await api('activity', { run_id: id });
  const failures = new Set(
    log.filter((l) => l.error && l.slug && bySlug[l.slug]?.enabled).map((l) => l.slug),
  );
  const retry =
    failures.size && r.status !== 'running'
      ? btn('retry', 'Retry failed boards (' + failures.size + ')', id, 'primary')
      : '';
  const entries = log
    .map((l) => {
      const c = l.error && l.slug && bySlug[l.slug];
      const actions = c
        ? [
            c.careers_url ? btn('link', 'Careers page ' + icon('upRight'), c.careers_url, 'link') : '',
            c.enabled ? btn('single', 'Retry', c.slug, 'link') : '',
          ].join('')
        : '';
      return `<div class="resultLine"><time>${esc(l.created.slice(11))} UTC</time>
      <span class="${l.error ? 'red' : ''}">${esc(l.message)}</span>
      <span class="row">${actions}</span></div>`;
    })
    .join('');
  modal(
    taskNames[r.task] + ' · ' + r.status,
    `<div class="spread"><p>${esc(r.message)}</p>${retry}</div>
    <div class="log">${entries}</div>`,
    true,
  );
}

function storagePanel(s) {
  return `<div class="panel metrics">${metric('SQLite on disk', (s.size / 1048576).toFixed(1) + ' MB', 'disk')}
    ${metric('Snapshots', number(s.job_snapshots), 'list')}${metric('Tracked role IDs', number(s.job_lifecycle), 'case')}
    ${metric('Backups', number(s.backups), 'folder')}</div>
    <div class="grid"><div class="panel pad stack">
    <h2>Data folder</h2><code>${esc(s.folder)}</code>
    <div>${btn('folder', icon('folder') + ' Open folder', '', '')}</div>
    <div class="detail"><h3>Retention</h3>
      <p class="muted">Two compressed snapshots per board, 90 days of changes and run history, 30 daily logs and 60 reports. Daily totals, role history, news and manual backups are retained.</p>
      <p class="muted">Compacting reclaims unused database space. It can take a few minutes.</p>
      ${btn('compact', 'Compact database', '', 'link')}</div>
    <div class="detail"><h3>News sources</h3>
      <p class="muted">${s.news ? 'API key configured.' : 'Optional. Add GNEWS_API_KEY or FINNHUB_API_KEY to a .env file in this folder. Restart the app to refresh this status.'}</p></div>
    </div>
    <div class="panel pad stack"><h2>Backups and migration</h2>
      <p class="muted">Create a complete, verified database copy in the backups folder. Copy it to a separate drive for protection against disk failure.</p>
      <div class="row">${btn('backup', icon('disk') + ' Back up now', '', 'primary')}${btn('folder', 'View backups', 'backups', 'link')}</div>
      <div class="detail"><h3>Import a legacy database</h3>
      <p class="muted">Select news.db from your old checkout before the first scan. This imports analytics, stars, news and the two latest snapshots per company if the old data folder is present. The original is left intact.</p>
      ${btn('import', 'Choose database…', '', '')}</div>
    </div></div>`;
}

async function loadData() {
  data = await api('board', { days });
  bySlug = Object.fromEntries(data.companies.map((c) => [c.slug, c]));
}

async function render() {
  const current = ++revision;
  navigation();
  live();
  let html;
  if (page === 'overview') html = overview();
  if (page === 'companies') html = listing();
  if (page === 'roles') {
    openRoles = await api('roles');
    html = listing();
  }
  if (page === 'runs') html = runHistory();
  if (page === 'storage') html = storagePanel(await api('storage'));
  if (page === 'schedule') html = automation();
  if (current !== revision) return;
  $('content').innerHTML = html;
  drawTable();
  chart();
  if (page === 'schedule') await preview();
}

async function navigate(id) {
  page = id;
  query = '';
  filter = '';
  offset = 0;
  if (id === 'schedule') schedule = await api('schedule');
  await render();
  window.scrollTo(0, 0);
}

async function poll() {
  if (refreshing) return;
  refreshing = true;
  try {
    const old = runs[0];
    runs = await api('activity');
    const latest = runs[0];
    if (latest?.id !== old?.id || latest?.status !== old?.status) {
      schedule = await api('schedule');
      await loadData();
      navigation();
      if (page !== 'schedule') await render();
    } else if (page === 'runs' && latest?.status === 'running') $('content').innerHTML = runHistory();
    live();
  } catch (err) {
    notify(err.message);
  } finally {
    refreshing = false;
  }
}

async function launch(task, slug = '', retry_run = null) {
  $('modal').close();
  if (starting || runs[0]?.status === 'running') return notify('A run is already in progress.');
  starting = true;
  live();
  try {
    await api('launch', { task, slug, retry_run });
    await poll();
    notify('Check Run history for results.');
  } finally {
    starting = false;
    live();
  }
}

async function click(action, v) {
  switch (action) {
    case 'nav':
      return navigate(v);
    case 'days':
      days = Number(v);
      offset = 0;
      await loadData();
      return render();
    case 'next':
      offset += size;
      return drawTable();
    case 'prev':
      offset = Math.max(0, offset - size);
      return drawTable();
    case 'add':
      return companyForm();
    case 'edit':
      return companyForm(bySlug[v]);
    case 'close':
      return $('modal').close();
    case 'detail':
      return detail(v);
    case 'enabled':
    case 'star':
      await api('toggle', { slug: v, field: action });
      await loadData();
      return render();
    case 'link':
      return api('link', { url: v });
    case 'folder':
      return api('folder', { folder: v });
    case 'retry':
      return launch('jobs', '', Number(v));
    case 'single':
      return launch('jobs', v);
    case 'run':
      return launch(v);
    case 'stop':
      await api('stop', { run_id: Number(v) });
      return poll();
    case 'log':
      return showLog(Number(v));
    case 'pause':
      await api('configure', { task: schedule.task, expression: schedule.expression, enabled: false });
      notify('Schedule disabled.');
      return navigate('schedule');
    case 'backup':
    case 'compact':
    case 'import': {
      const result = await api(action);
      if (result == null) return;
      notify(
        action === 'backup'
          ? 'Backup created and verified.'
          : action === 'compact'
            ? 'Database compacted.'
            : number(result) + ' legacy rows imported.',
      );
      await loadData();
      return render();
    }
  }
}

document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-action]');
  $('menu').hidden = b?.dataset.action !== 'menu' || !$('menu').hidden;
  $('more').setAttribute('aria-expanded', String(!$('menu').hidden));
  if (!b || b.disabled || b.dataset.action === 'menu') return;
  const busy = ['backup', 'compact', 'import', 'pause'].includes(b.dataset.action);
  const label = b.innerHTML;
  if (busy) {
    b.disabled = true;
    b.textContent = 'Working…';
  }
  try {
    await click(b.dataset.action, b.dataset.value);
  } catch (err) {
    notify(err.message);
  } finally {
    if (busy) {
      b.disabled = false;
      b.innerHTML = label;
    }
  }
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    $('menu').hidden = true;
    $('more').setAttribute('aria-expanded', 'false');
  }
});
document.addEventListener('input', (e) => {
  if (e.target.id === 'search') {
    query = e.target.value;
    offset = 0;
    drawTable();
  }
  if (['expr', 'at', 'frequency'].includes(e.target.id)) preview();
});
document.addEventListener('change', (e) => {
  if (e.target.id === 'filter') {
    filter = e.target.value;
    offset = 0;
    drawTable();
  }
  if (['change', 'day'].includes(e.target.id)) detailRows().catch((err) => notify(err.message));
});
document.addEventListener('submit', async (e) => {
  e.preventDefault();
  const submit = e.submitter;
  submit.disabled = true;
  try {
    if (e.target.id === 'companyForm') {
      const payload = Object.fromEntries(new FormData(e.target));
      const slug = await api('save', payload);
      $('modal').close();
      await loadData();
      if (payload.original) await render();
      else {
        page = 'companies';
        query = slug;
        offset = 0;
        filter = '';
        await render();
      }
      notify(payload.original ? 'Company updated.' : 'Company added. Use the play button to scan it now.');
    } else {
      await api('configure', scheduleInput());
      await navigate('schedule');
      notify('Schedule saved.');
    }
  } catch (err) {
    notify(err.message);
  } finally {
    submit.disabled = false;
  }
});
window.addEventListener('resize', chart);
window.addEventListener(
  'pywebviewready',
  async () => {
    try {
      $('add').innerHTML = icon('plus') + ' Add company';
      $('more').innerHTML = icon('down');
      $('menu').innerHTML = Object.entries(taskNames)
        .map(([key, label]) => btn('run', label, key, ''))
        .join('');
      await loadData();
      schedule = await api('schedule');
      runs = await api('activity');
      await render();
      setInterval(poll, 2500);
    } catch (err) {
      $('content').innerHTML = empty('Could not open the workspace', err.message);
    }
  },
  { once: true },
);
