/* 카드뉴스: 옆으로 넘기는 카드 묶음 (점 표시, 이전/다음 버튼) */
document.querySelectorAll('.cardnews').forEach(sec => {
  const track = sec.querySelector('.cn-track');
  const cards = [...track.querySelectorAll('.cn-card')];
  const dots = sec.querySelector('.cn-dots');
  const prev = sec.querySelector('.cn-prev');
  const next = sec.querySelector('.cn-next');

  cards.forEach((c, i) => {
    const d = document.createElement('button');
    d.type = 'button';
    d.setAttribute('aria-label', `${i + 1}번째 카드`);
    d.addEventListener('click', () => go(i));
    dots.appendChild(d);
  });

  const step = () => cards[1] ? cards[1].offsetLeft - cards[0].offsetLeft : track.clientWidth;
  const current = () => Math.round(track.scrollLeft / step());
  // 마지막으로 갈 수 있는 카드 번호 (PC처럼 여러 장이 보이면 끝까지 밀리지 않음)
  const lastIndex = () => Math.min(cards.length - 1, Math.ceil((track.scrollWidth - track.clientWidth) / step() - 0.01));
  // 넘어가는 중에 또 누르면, 지금 위치가 아니라 가려던 카드 기준으로 한 장 더 넘김
  let target = null, settle;
  const base = () => (target !== null ? target : current());
  function go(i) {
    i = Math.max(0, Math.min(lastIndex(), i));
    target = i;
    track.scrollTo({ left: cards[i].offsetLeft - cards[0].offsetLeft, behavior: 'smooth' });
  }
  const done = () => { target = null; update(); };
  track.addEventListener('scrollend', done);
  track.addEventListener('scroll', () => { clearTimeout(settle); settle = setTimeout(done, 150); }, { passive: true });
  track.addEventListener('pointerdown', () => { target = null; });
  function update() {
    const i = target !== null ? target : current();
    const atEnd = track.scrollLeft + track.clientWidth >= track.scrollWidth - 4;
    [...dots.children].forEach((d, k) => d.classList.toggle('on', k === i));
    prev.disabled = track.scrollLeft <= 4;
    next.disabled = atEnd;
  }
  prev.addEventListener('click', () => go(base() - 1));
  next.addEventListener('click', () => go(base() + 1));
  track.addEventListener('keydown', e => {
    if (e.key === 'ArrowRight') { e.preventDefault(); go(base() + 1); }
    if (e.key === 'ArrowLeft')  { e.preventDefault(); go(base() - 1); }
  });
  track.addEventListener('scroll', () => requestAnimationFrame(update), { passive: true });
  window.addEventListener('resize', update);
  update();
});
