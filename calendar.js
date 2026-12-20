/* =============================================================
   진료 일정 달력
   - 평소 요일별 진료는 WEEKLY 에 있습니다.
   - 공휴일이나 평소와 다른 날은 schedule.json 에 있습니다.
     사이트 주소 뒤에 ?admin 을 붙여 관리자 모드로 들어가면 달력에서 바로 고칠 수 있습니다.
     type: 'off'(휴진) | 'normal'(정상) | 'am'(오전만) | 'pm'(오후부터) | 'night'(오후·야간) | 'full'(종일)
   ============================================================= */

const WEEKLY = {
  0: { type: 'off',    short: '휴진',      text: '정기 휴진 (일요일)' },
  1: { type: 'normal', short: '정상 진료', text: '09:30 ~ 18:00 (휴게 13:00 ~ 14:00)' },
  2: { type: 'normal', short: '정상 진료', text: '09:30 ~ 18:00 (휴게 13:00 ~ 14:00)' },
  3: { type: 'normal', short: '정상 진료', text: '09:30 ~ 18:00 (휴게 13:00 ~ 14:00)' },
  4: { type: 'night',  short: '야간 진료', text: '오전 휴진 · 14:00 ~ 20:30 (휴게 17:30 ~ 18:00)' },
  5: { type: 'normal', short: '정상 진료', text: '09:30 ~ 18:00 (휴게 13:00 ~ 14:00)' },
  6: { type: 'am',     short: '오전 진료', text: '09:30 ~ 13:00' },
};

const TYPES = {
  off:    { name: '휴진',        short: '휴진' },
  normal: { name: '정상 진료',   short: '정상 진료' },
  am:     { name: '오전만 진료', short: '오전 진료' },
  pm:     { name: '오후부터 진료', short: '오후 진료' },
  night:  { name: '오후 · 야간', short: '야간 진료' },
  full:   { name: '종일 진료',   short: '종일 진료' },
};

// 관리자 저장 위치: GitHub Pages가 main 브랜치를 그대로 공개한다.
const REPO = { owner: 'koory7909', name: 'devgod', branch: 'main', path: 'schedule.json' };
const TOKEN_KEY = 'devgod-admin-token';

(function () {
  const root = document.getElementById('calendar');
  if (!root) return;

  const titleEl = root.querySelector('.cal-title');
  const grid = root.querySelector('.cal-grid');
  const detail = root.querySelector('.cal-detail');
  const today = new Date();
  let view = new Date(today.getFullYear(), today.getMonth(), 1);
  let special = {};
  let loadFailed = false;
  let picked = null;
  let admin = null; // { token } 관리자 모드일 때만

  const pad = n => String(n).padStart(2, '0');
  const key = (y, m, d) => `${y}-${pad(m + 1)}-${pad(d)}`;
  const DAYS = ['일', '월', '화', '수', '목', '금', '토'];
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const safeType = t => (TYPES[t] ? t : 'normal');

  function infoFor(y, m, d) {
    return special[key(y, m, d)] || WEEKLY[new Date(y, m, d).getDay()];
  }

  function showDetail(y, m, d) {
    picked = [y, m, d];
    const info = infoFor(y, m, d);
    const dow = DAYS[new Date(y, m, d).getDay()];
    detail.innerHTML = `<b>${m + 1}월 ${d}일 (${dow})</b> <span class="tag t-${safeType(info.type)}">${esc(info.short)}</span><br>${esc(info.text)}`
      + (loadFailed ? '<br><small class="cal-warn">공휴일 등 특별 일정을 불러오지 못했습니다. 전화로 확인해 주세요.</small>' : '');
  }

  function render() {
    const y = view.getFullYear(), m = view.getMonth();
    titleEl.textContent = `${y}년 ${m + 1}월`;
    grid.innerHTML = '';
    DAYS.forEach((d, i) => {
      const h = document.createElement('div');
      h.className = 'cal-head' + (i === 0 ? ' sun' : i === 6 ? ' sat' : '');
      h.textContent = d;
      grid.appendChild(h);
    });
    const first = new Date(y, m, 1).getDay();
    const last = new Date(y, m + 1, 0).getDate();
    for (let i = 0; i < first; i++) grid.appendChild(document.createElement('div'));
    for (let d = 1; d <= last; d++) {
      const info = infoFor(y, m, d);
      const cell = document.createElement('button');
      cell.type = 'button';
      cell.className = `cal-day t-${safeType(info.type)}` + (special[key(y, m, d)] ? ' special' : '');
      if (y === today.getFullYear() && m === today.getMonth() && d === today.getDate()) cell.classList.add('today');
      cell.innerHTML = `<span class="num">${d}</span><span class="lbl">${esc(info.short)}</span>`;
      cell.setAttribute('aria-label', `${m + 1}월 ${d}일 ${info.text}` + (admin ? ' (눌러서 수정)' : ''));
      cell.addEventListener('click', () => { showDetail(y, m, d); if (admin) openEditor(y, m, d); });
      grid.appendChild(cell);
    }
    if (picked && picked[0] === y && picked[1] === m) showDetail(y, m, picked[2]);
    else if (y === today.getFullYear() && m === today.getMonth()) showDetail(y, m, today.getDate());
    else showDetail(y, m, 1);
  }

  root.querySelector('.cal-prev').addEventListener('click', () => { view.setMonth(view.getMonth() - 1); render(); });
  root.querySelector('.cal-next').addEventListener('click', () => { view.setMonth(view.getMonth() + 1); render(); });
  render();

  fetch('schedule.json', { cache: 'no-cache' })
    .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(data => { special = data.special || {}; render(); })
    .catch(() => { loadFailed = true; render(); });

  /* ---------- 관리자 모드 ---------- */

  const api = (path, opts = {}) => fetch(`https://api.github.com/repos/${REPO.owner}/${REPO.name}${path}`, {
    ...opts,
    headers: { Accept: 'application/vnd.github+json', Authorization: `Bearer ${admin.token}`, ...(opts.headers || {}) },
  });
  const toB64 = s => { let b = ''; new TextEncoder().encode(s).forEach(c => { b += String.fromCharCode(c); }); return btoa(b); };
  const fromB64 = s => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/\s/g, '')), c => c.charCodeAt(0)));
  console.assert(fromB64(toB64('휴진 · 09:30')) === '휴진 · 09:30', 'base64 한글 왕복');

  let bar, dlg;

  async function verify(token) {
    const r = await fetch(`https://api.github.com/repos/${REPO.owner}/${REPO.name}`, {
      headers: { Accept: 'application/vnd.github+json', Authorization: `Bearer ${token}` },
    });
    if (!r.ok) return false;
    const repo = await r.json();
    return !!(repo.permissions && repo.permissions.push);
  }

  async function loadFromRepo() {
    const r = await api(`/contents/${REPO.path}?ref=${REPO.branch}`, { cache: 'no-store' });
    if (!r.ok) throw new Error(`불러오기 실패 (${r.status})`);
    const f = await r.json();
    return { sha: f.sha, data: JSON.parse(fromB64(f.content)) };
  }

  // 같은 날짜를 다른 기기에서 동시에 고쳐도 덮어쓰지 않도록, 매번 최신 파일을 받아 그 위에 바꾼다.
  async function saveDay(k, value, message) {
    for (let attempt = 0; attempt < 2; attempt++) {
      const { sha, data } = await loadFromRepo();
      data.special = data.special || {};
      if (value) data.special[k] = value; else delete data.special[k];
      const sorted = {};
      Object.keys(data.special).sort().forEach(d => { sorted[d] = data.special[d]; });
      data.special = sorted;
      const r = await api(`/contents/${REPO.path}`, {
        method: 'PUT',
        body: JSON.stringify({ message, content: toB64(JSON.stringify(data, null, 2) + '\n'), sha, branch: REPO.branch }),
      });
      if (r.ok) { special = sorted; return; }
      if (r.status !== 409 && r.status !== 422) throw new Error(`저장 실패 (${r.status})`);
    }
    throw new Error('다른 곳에서 동시에 수정되어 저장하지 못했습니다. 다시 시도해 주세요.');
  }

  function setStatus(text, isError) {
    const s = bar.querySelector('.adm-status');
    s.textContent = text;
    s.classList.toggle('err', !!isError);
  }

  function startAdmin(token) {
    admin = { token };
    bar = document.createElement('div');
    bar.className = 'adm-bar';
    bar.innerHTML = '<b>관리자 모드</b><span class="adm-status" role="status">날짜를 누르면 진료 일정을 고칠 수 있습니다.</span><button type="button" class="adm-out">로그아웃</button>';
    root.prepend(bar);
    bar.querySelector('.adm-out').addEventListener('click', () => {
      localStorage.removeItem(TOKEN_KEY);
      location.href = location.pathname;
    });
    loadFromRepo().then(({ data }) => { special = data.special || {}; loadFailed = false; render(); })
      .catch(e => setStatus(e.message, true));
    render();
  }

  function openEditor(y, m, d) {
    const k = key(y, m, d);
    const cur = infoFor(y, m, d);
    const weekly = WEEKLY[new Date(y, m, d).getDay()];
    if (!dlg) {
      dlg = document.createElement('dialog');
      dlg.className = 'adm-dialog';
      document.body.appendChild(dlg);
    }
    dlg.innerHTML = `
      <form method="dialog">
        <h3>${y}년 ${m + 1}월 ${d}일 (${DAYS[new Date(y, m, d).getDay()]})</h3>
        <label>진료 형태
          <select name="type">${Object.entries(TYPES).map(([t, v]) => `<option value="${t}"${t === cur.type ? ' selected' : ''}>${v.name}</option>`).join('')}</select>
        </label>
        <label>달력에 보일 글자 <small>(10자 이내)</small>
          <input name="short" maxlength="10" required value="${esc(cur.short)}">
        </label>
        <label>자세한 안내 <small>(60자 이내)</small>
          <input name="text" maxlength="60" required value="${esc(cur.text)}">
        </label>
        <p class="adm-note">${special[k] ? '평소와 다른 날로 저장되어 있습니다.' : `평소 ${esc(weekly.short)}인 날입니다.`}</p>
        <div class="adm-actions">
          ${special[k] ? '<button type="button" class="btn btn-outline adm-reset">평소대로 되돌리기</button>' : ''}
          <button type="button" class="btn btn-outline adm-cancel">취소</button>
          <button type="submit" class="btn adm-save">저장</button>
        </div>
      </form>`;
    const f = dlg.querySelector('form');
    f.type.addEventListener('change', () => { f.short.value = TYPES[f.type.value].short; });
    dlg.querySelector('.adm-cancel').addEventListener('click', () => dlg.close());

    const run = async (value, msg) => {
      dlg.querySelectorAll('button').forEach(b => { b.disabled = true; });
      setStatus('저장하는 중…');
      try {
        await saveDay(k, value, msg);
        dlg.close();
        render();
        setStatus(`${m + 1}월 ${d}일을 저장했습니다. 사이트에는 약 1분 뒤 반영됩니다.`);
      } catch (e) {
        dlg.querySelectorAll('button').forEach(b => { b.disabled = false; });
        setStatus(e.message, true);
      }
    };
    const reset = dlg.querySelector('.adm-reset');
    if (reset) reset.addEventListener('click', () => run(null, `진료 일정: ${k} 평소대로`));
    f.addEventListener('submit', e => {
      e.preventDefault();
      const value = { type: safeType(f.type.value), short: f.short.value.trim().slice(0, 10), text: f.text.value.trim().slice(0, 60) };
      if (!value.short || !value.text) return;
      run(value, `진료 일정: ${k} ${value.short}`);
    });
    dlg.showModal();
  }

  function askToken() {
    const d = document.createElement('dialog');
    d.className = 'adm-dialog';
    d.innerHTML = `
      <form method="dialog">
        <h3>관리자 로그인</h3>
        <p class="adm-note">이 저장소에 쓰기 권한이 있는 GitHub 토큰을 넣어 주세요. 토큰은 이 기기 브라우저에만 저장됩니다.</p>
        <label>GitHub 토큰 <input name="token" type="password" autocomplete="off" required></label>
        <p class="adm-err" role="alert"></p>
        <div class="adm-actions">
          <button type="button" class="btn btn-outline adm-cancel">취소</button>
          <button type="submit" class="btn adm-save">로그인</button>
        </div>
      </form>`;
    document.body.appendChild(d);
    const f = d.querySelector('form');
    d.querySelector('.adm-cancel').addEventListener('click', () => d.close());
    f.addEventListener('submit', async e => {
      e.preventDefault();
      const token = f.token.value.trim();
      const err = d.querySelector('.adm-err');
      err.textContent = '확인하는 중…';
      try {
        if (!(await verify(token))) { err.textContent = '이 토큰으로는 일정을 고칠 수 없습니다. 저장소 쓰기 권한을 확인해 주세요.'; return; }
      } catch { err.textContent = 'GitHub에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.'; return; }
      localStorage.setItem(TOKEN_KEY, token);
      d.close();
      startAdmin(token);
    });
    d.showModal();
  }

  const saved = localStorage.getItem(TOKEN_KEY);
  if (saved) startAdmin(saved);
  else if (new URLSearchParams(location.search).has('admin')) askToken();
})();
