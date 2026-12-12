// Watchlists stay in this browser. The server publishes only common market observations.
const savedKey = 'minicars.watch.v1';
let saved = {}, frames = [], viewingWatch = false, stale = false;
const baseline = new Map();

function readWatch() {
  try {
    const value = JSON.parse(localStorage.getItem(savedKey) || '{}');
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      saved = Object.fromEntries(Object.entries(value).filter(([key, row]) =>
        /^[a-f0-9]{32}$/.test(key) && row && typeof row.name === 'string' && Number.isFinite(Date.parse(row.seen))));
    }
  } catch { $('#watch-status').textContent = '이 브라우저의 저장 기록을 읽을 수 없습니다.'; }
}

function persistWatch() {
  try { localStorage.setItem(savedKey, JSON.stringify(saved)); }
  catch { $('#watch-status').textContent = '브라우저 저장을 사용할 수 없어 이번 방문에만 유지됩니다.'; }
}

function toggleModel(item) {
  if (saved[item.model]) {
    delete saved[item.model];
    baseline.delete(item.model);
  } else {
    const current = frames.at(-1)?.updated || item.checked;
    saved[item.model] = {name:item.name, brand:item.brand, seen:current};
    baseline.set(item.model, current);
  }
  persistWatch();
  render();
}

function watchButton(item) {
  const active = Boolean(saved[item.model]);
  const button = element('button', active ? '관심 해제' : '♡ 관심 저장');
  button.type = 'button';
  button.setAttribute('aria-pressed', String(active));
  button.setAttribute('aria-label', item.name + ' ' + button.textContent);
  button.onclick = () => toggleModel(item);
  return button;
}

function compareOffers(oldOffers, newOffers, frame, previous) {
  const changes = [];
  const shops = new Set(oldOffers.map(o => o[1]));
  const added = [...new Set(newOffers.map(o => o[1]))].filter(s => !shops.has(s) && !previous.issues.includes(s));
  if (added.length) changes.push('새로 확인한 판매처 ' + added.join(', '));
  if (newOffers.some(o => previous.sold[o[3]])) changes.push('품절 후 재입고 확인');
  if (oldOffers.length && newOffers.length && !oldOffers.some(o => frame.issues.includes(o[1]))
      && !newOffers.some(o => previous.issues.includes(o[1]))) {
    const diff = Math.min(...newOffers.map(o => o[2])) - Math.min(...oldOffers.map(o => o[2]));
    if (diff) changes.push('확인 최저가 ' + Math.abs(diff).toLocaleString('ko-KR') + '원 ' + (diff < 0 ? '하락' : '상승'));
  }
  if (!newOffers.length && oldOffers.length && oldOffers.every(o => frame.sold[o[3]])) changes.push('이전 판매 상품 품절 확인');
  return changes;
}

function renderWatch() {
  const panel = $('#watch-list');
  panel.replaceChildren();
  const entries = Object.entries(saved);
  $('#watch-count').textContent = String(entries.length);
  panel.hidden = !viewingWatch;
  $('#watch-toggle').setAttribute('aria-expanded', String(viewingWatch));
  if (!viewingWatch) return;
  if (!entries.length) panel.append(element('p','상품의 ♡ 관심 저장을 누르면 여기에 모입니다.'));
  for (const [key, model] of entries) {
    const row = document.createElement('article');
    const body = document.createElement('div');
    body.append(element('h2',model.name));
    const offers = items.filter(i => i.model === key).sort((a,b) => a.price-b.price);
    if (offers.length) {
      const pictured = offers.find(o => o.image);
      if (pictured) {
        const img = document.createElement('img');
        img.src = pictured.image;
        img.alt = pictured.name;
        img.loading = 'lazy';
        row.append(img);
      }
      body.append(element('strong','확인 최저가 ' + offers[0].price.toLocaleString('ko-KR') + '원'));
      for (const offer of offers) {
        const link = element('a',offer.shop + ' · ' + offer.price.toLocaleString('ko-KR') + '원 · ' + date(offer.checked));
        link.href = offer.url;
        body.append(link);
      }
    } else body.append(element('p',stale ? '조사 갱신 대기' : '현재 확인된 판매 상품 없음'));
    const since = baseline.get(key) || model.seen;
    baseline.set(key, since);
    const messages = [];
    if (!stale) {
      for (let i=1; i<frames.length; i++) {
        const curr = frames[i], prev = frames[i-1];
        if (curr.updated <= since) continue;
        const events = compareOffers(prev.offers.filter(o=>o[0]===key),curr.offers.filter(o=>o[0]===key),curr,prev);
        if (events.length) messages.push(date(curr.updated) + ' · ' + events.join(' / '));
      }
    }
    const priorShops = new Set(frames.flatMap(f=>f.offers.filter(o=>o[0]===key).map(o=>o[1])));
    const failures = (frames.at(-1)?.issues || []).filter(s=>priorShops.has(s));
    if (failures.length) messages.push('판매처 조회 실패 · ' + failures.join(', '));
    for (const message of messages.reverse()) body.append(element('small',message));
    if (!messages.length) body.append(element('small',frames.length < 2 ? '주간 비교 자료를 기다리는 중입니다.' : '최근 기록에서 확인된 변화가 없습니다.'));
    if (!stale && frames.length && model.seen !== frames.at(-1).updated) {
      model.seen = frames.at(-1).updated;
      persistWatch();
    }
    body.append(watchButton({...model, model:key}));
    row.append(body);
    panel.append(row);
  }
}
