/* =============================================================
   진료 일정 달력
   - 평소 요일별 진료는 WEEKLY 에 있습니다.
   - 공휴일이나 평소와 다른 날은 SPECIAL 에 날짜를 추가하세요.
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

const SPECIAL = {
  '2026-12-25': { type: 'off',  short: '성탄절 휴진', text: '성탄절 휴진' },
  '2026-12-30': { type: 'pm',   short: '오후 2시~',   text: '오전 휴진 · 오후 2시 진료 시작' },
  '2026-12-31': { type: 'full', short: '종일 진료',   text: '오전 진료 · 오후/야간 진료' },
  '2027-01-01': { type: 'off',  short: '신정 휴진',   text: '신정 휴진' },
};

(function () {
  const root = document.getElementById('calendar');
  if (!root) return;

  const titleEl = root.querySelector('.cal-title');
  const grid = root.querySelector('.cal-grid');
  const detail = root.querySelector('.cal-detail');
  const today = new Date();
  let view = new Date(today.getFullYear(), today.getMonth(), 1);

  const pad = n => String(n).padStart(2, '0');
  const key = (y, m, d) => `${y}-${pad(m + 1)}-${pad(d)}`;
  const DAYS = ['일', '월', '화', '수', '목', '금', '토'];

  function infoFor(y, m, d) {
    return SPECIAL[key(y, m, d)] || WEEKLY[new Date(y, m, d).getDay()];
  }

  function showDetail(y, m, d) {
    const info = infoFor(y, m, d);
    const dow = DAYS[new Date(y, m, d).getDay()];
    detail.innerHTML = `<b>${m + 1}월 ${d}일 (${dow})</b> <span class="tag t-${info.type}">${info.short}</span><br>${info.text}`;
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
      const isSpecial = !!SPECIAL[key(y, m, d)];
      const cell = document.createElement('button');
      cell.type = 'button';
      cell.className = `cal-day t-${info.type}` + (isSpecial ? ' special' : '');
      if (y === today.getFullYear() && m === today.getMonth() && d === today.getDate()) cell.classList.add('today');
      cell.innerHTML = `<span class="num">${d}</span><span class="lbl">${info.short}</span>`;
      cell.setAttribute('aria-label', `${m + 1}월 ${d}일 ${info.text}`);
      cell.addEventListener('click', () => showDetail(y, m, d));
      grid.appendChild(cell);
    }
    if (y === today.getFullYear() && m === today.getMonth()) showDetail(y, m, today.getDate());
    else showDetail(y, m, 1);
  }

  root.querySelector('.cal-prev').addEventListener('click', () => { view.setMonth(view.getMonth() - 1); render(); });
  root.querySelector('.cal-next').addEventListener('click', () => { view.setMonth(view.getMonth() + 1); render(); });
  render();
})();
