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
};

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
        <span class="logo-text">연세앤치과<small>YONSEI ANNE DENTAL CLINIC</small></span>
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
  bar.innerHTML = `
    <a href="${CLINIC.booking}" target="_blank" rel="noopener">🗓️<span>네이버 예약</span></a>
    <a href="${CLINIC.tel}">📞<span>전화</span></a>
    <a href="${CLINIC.map}" target="_blank" rel="noopener">📍<span>지도</span></a>`;
  document.body.append(bar);

  // 페이지 안의 [data-link] 버튼에 주소 채우기
  document.querySelectorAll('[data-link]').forEach(a => {
    const k = a.dataset.link;
    if (CLINIC[k]) a.href = CLINIC[k];
  });
})();
