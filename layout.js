/* =============================================================
   모든 페이지에 공통으로 들어가는 머리말(메뉴), 꼬리말, 휴대폰 하단 바
   - 메뉴나 연락처를 바꿀 때는 이 파일만 고치면 모든 페이지에 반영됩니다.
   ============================================================= */

const CLINIC = {
  phone: '032-561-7522',
  tel: 'tel:0325617522',
  // 네이버 예약 페이지 주소를 알게 되면 아래 booking 값을 바꿔 주세요.
  booking: 'https://map.naver.com/p/entry/place/1312462643',
  map: 'https://map.naver.com/p/entry/place/1312462643',
  blog: 'https://blog.naver.com/ysannedent1',
};

const ICON = {
  booking: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M3 10h18M8 3v4M16 3v4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><path d="M8.5 15l2.2 2.2 4.8-4.8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  tel: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.6 3.5l2.6-.4 1.6 4.2-2 1.4a12 12 0 0 0 6.5 6.5l1.4-2 4.2 1.6-.4 2.6a2 2 0 0 1-2.1 1.7C10.6 18.6 5.4 13.4 4.9 5.6a2 2 0 0 1 1.7-2.1z" fill="currentColor"/></svg>',
  map: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 22s7-6.4 7-12a7 7 0 1 0-14 0c0 5.6 7 12 7 12z" fill="currentColor"/><circle cx="12" cy="10" r="2.6" fill="#fff"/></svg>',
  blog: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2h-7l-4 3v-3H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z" fill="currentColor"/><path d="M7 8.5h10M7 12h6" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/></svg>',
};

const ACTIONS = [
  { key: 'booking', cls: 'naver', title: '네이버 예약', sub: '원하는 시간에 예약', ext: true },
  { key: 'tel',     cls: 'call',  title: '전화 예약',   sub: '032-561-7522',     ext: false },
  { key: 'map',     cls: 'map',   title: '지도 · 길찾기', sub: '아라역 1번 출구',  ext: true },
  { key: 'blog',    cls: 'blog',  title: '블로그',      sub: '병원 소식 보기',    ext: true },
];
const extAttr = a => a.ext ? ' target="_blank" rel="noopener"' : '';

const MENU = [
  { href: 'gum.html',       name: '잇몸 치료' },
  { href: 'implant.html',   name: '임플란트' },
  { href: 'general.html',   name: '일반 진료' },
  { href: 'prosthetic.html',name: '보철 · 심미' },
  { href: 'ortho.html',     name: '치아 교정' },
  { href: 'kids.html',      name: '어린이 진료' },
  { href: 'about.html',     name: '병원 소개' },
];

(function () {
  const here = location.pathname.split('/').pop() || 'index.html';

  const header = document.createElement('header');
  header.className = 'site-header';
  header.innerHTML = `
    <div class="container header-inner">
      <a href="index.html" class="logo">
        <svg viewBox="0 0 32 32" width="28" height="28" aria-hidden="true"><path d="M9 4c-3.5 0-6 2.8-6 6.6 0 3.3 1.6 5.4 2.6 8.6.9 3 1.2 8.8 3.9 8.8 2.4 0 2.4-6.3 4.5-6.3h4c2.1 0 2.1 6.3 4.5 6.3 2.7 0 3-5.8 3.9-8.8 1-3.2 2.6-5.3 2.6-8.6C29 6.8 26.5 4 23 4c-2.8 0-4.3 1.6-7 1.6S11.8 4 9 4z" fill="currentColor"/></svg>
        <span class="logo-text"><span class="logo-name">연세<span class="anne">앤</span>치과</span><small>YONSEI ANNE DENTAL CLINIC</small></span>
      </a>
      <a class="btn btn-sm header-call" href="${CLINIC.tel}">📞 ${CLINIC.phone}</a>
    </div>
    <nav class="menu" aria-label="진료 과목">
      <div class="container menu-inner">
        ${MENU.map(m => `<a href="${m.href}"${m.href === here ? ' class="active" aria-current="page"' : ''}>${m.name}</a>`).join('')}
      </div>
    </nav>`;
  document.body.prepend(header);

  const footer = document.createElement('footer');
  footer.className = 'site-footer';
  footer.innerHTML = `
    <div class="container">
      <p class="footer-name">연세앤치과의원</p>
      <p>대표자 구순자 · 사업자등록번호 701-90-01684</p>
      <p>인천 검단구 이음5로 60, JS프라자 5층 · 전화 ${CLINIC.phone}</p>
      <p class="copy">© 연세앤치과의원</p>
    </div>`;
  document.body.append(footer);

  const bar = document.createElement('nav');
  bar.className = 'bottom-bar';
  bar.setAttribute('aria-label', '빠른 메뉴');
  const short = { booking: '예약', tel: '전화', map: '지도', blog: '블로그' };
  bar.innerHTML = ACTIONS.map(a =>
    `<a class="bb-${a.cls}" href="${CLINIC[a.key]}"${extAttr(a)}><span class="bb-ico">${ICON[a.key]}</span><span>${short[a.key]}</span></a>`).join('');
  document.body.append(bar);

  // 페이지 안의 [data-actions] 자리에 큰 버튼 4개 넣기
  document.querySelectorAll('[data-actions]').forEach(sec => {
    sec.innerHTML = `<div class="container actions-inner">` + ACTIONS.map(a =>
      `<a class="action action-${a.cls}" href="${CLINIC[a.key]}"${extAttr(a)}>
         <span class="action-ico">${ICON[a.key]}</span>
         <span class="action-txt"><b>${a.title}</b><small>${a.sub}</small></span>
         <span class="action-arrow" aria-hidden="true">›</span>
       </a>`).join('') + `</div>`;
  });

  // 페이지 안의 [data-link] 버튼에 주소 채우기
  document.querySelectorAll('[data-link]').forEach(a => {
    const k = a.dataset.link;
    if (CLINIC[k]) a.href = CLINIC[k];
  });
})();
