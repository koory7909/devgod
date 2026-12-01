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
  function go(i) {
    i = Math.max(0, Math.min(cards.length - 1, i));
    track.scrollTo({ left: cards[i].offsetLeft - cards[0].offsetLeft, behavior: 'smooth' });
  }
  function update() {
    const i = current();
    const atEnd = track.scrollLeft + track.clientWidth >= track.scrollWidth - 4;
    [...dots.children].forEach((d, k) => d.classList.toggle('on', k === i));
    prev.disabled = track.scrollLeft <= 4;
    next.disabled = atEnd;
  }
  prev.addEventListener('click', () => go(current() - 1));
  next.addEventListener('click', () => go(current() + 1));
  track.addEventListener('keydown', e => {
    if (e.key === 'ArrowRight') { e.preventDefault(); go(current() + 1); }
    if (e.key === 'ArrowLeft')  { e.preventDefault(); go(current() - 1); }
  });
  track.addEventListener('scroll', () => requestAnimationFrame(update), { passive: true });
  window.addEventListener('resize', update);
  update();
});
