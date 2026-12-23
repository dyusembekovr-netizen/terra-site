// Мобильное меню
const bg = document.querySelector('.bg');
const nav = document.querySelector('header nav');
if (bg && nav) {
  bg.onclick = () => bg.setAttribute('aria-expanded', nav.classList.toggle('open'));
}

// Переключатель видимости пароля
const eye = document.getElementById('eye');
if (eye) {
  eye.onclick = (e) => {
    e.preventDefault();
    const pw = eye.parentElement.querySelector('input');
    if (!pw) return;
    pw.type = pw.type === 'password' ? 'text' : 'password';
    eye.textContent = pw.type === 'password' ? 'Көрсету' : 'Жасыру';
  };
}

// Заполнение времени и гостей на странице бронирования
const bk = document.getElementById('bk');
if (bk) {
  const pad = n => String(n).padStart(2, '0');
  if (bk.booking_time) {
    bk.booking_time.innerHTML = Array.from({ length: 11 }, (_, i) => `<option value="${12 + i}:00">${12 + i}:00</option>`).join('');
  }
  if (bk.guests) {
    bk.guests.innerHTML = Array.from({ length: 10 }, (_, i) => `<option value="${i + 1}">${i + 1}</option>`).join('');
  }
  if (bk.booking_date) {
    const t = new Date();
    bk.booking_date.min = `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`;
  }
}

// Быстрый фильтр категорий на странице меню
const tb = document.querySelector('.tabs');
if (tb) {
  tb.onclick = (e) => {
    const c = e.target.dataset.c;
    if (!c) return;
    tb.querySelectorAll('button[data-c]').forEach(b => b.classList.toggle('on', b === e.target));
    document.querySelectorAll('.grp').forEach(g => {
      g.hidden = c !== 'all' && g.dataset.c !== c;
    });
  };
}

// Лайтбокс галереи на главной
const gi = [...document.querySelectorAll('.gal img')];
if (gi.length) {
  const lb = document.createElement('div');
  lb.className = 'lb';
  lb.hidden = true;
  lb.innerHTML = `<button class="lx" aria-label="Жабу">✕</button>
    <button class="lp" data-d="-1">‹</button>
    <img alt="">
    <button class="lq" data-d="1">›</button>`;
  document.body.append(lb);
  let i = 0;
  const sh = n => {
    i = (n + gi.length) % gi.length;
    lb.querySelector('img').src = gi[i].src;
    lb.querySelector('img').alt = gi[i].alt;
    lb.hidden = false;
  };
  gi.forEach((g, n) => g.onclick = () => sh(n));
  lb.onclick = e => {
    const d = e.target.dataset.d;
    if (d) sh(i + +d);
    else if (e.target.tagName !== 'IMG') lb.hidden = true;
  };
  addEventListener('keydown', e => {
    if (lb.hidden) return;
    if (e.key === 'Escape') lb.hidden = true;
    if (e.key === 'ArrowRight') sh(i + 1);
    if (e.key === 'ArrowLeft') sh(i - 1);
  });
}
