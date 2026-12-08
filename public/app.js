const $ = selector => document.querySelector(selector);
const stamp = $('#stamp'), grid = $('#grid');
const date = iso => new Intl.DateTimeFormat('ko-KR',{dateStyle:'medium',timeZone:'Asia/Seoul'}).format(new Date(iso));
let brand = '전체', items = [];
function element(tag, value) {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}
function classify(item) {
  if (item.line !== '라인 미표기') return item.line;
  const name = item.name;
  if (item.brand === 'Hot Wheels' && ['TH','STH'].includes(item.rare)) return '메인라인';
  if (item.brand === 'MINI GT') {
    if (/(^|[^0-9])007([^0-9]|$)|제임스 본드/i.test(name)) return '007 컬렉션';
    if (/미니지티\(\d+|MGT\d+/i.test(name)) return 'MINI GT 넘버 시리즈';
  }
  if (item.brand === 'POP RACE') {
    if (/다크\s*크롬\s*시리즈|dark chrome series/i.test(name)) return '다크크롬 시리즈';
    if (/x\s*(이노\s*64|inno\s*64)/i.test(name)) return 'INNO64 협업';
    if (/bape|베이프/i.test(name)) return 'BAPE 협업';
    if (/xcartoys/i.test(name)) return 'XCARTOYS 협업';
    if (/PR64[- ]?\d+/i.test(name)) return 'PR64 넘버 시리즈';
  }
  return item.line;
}
function populateFilters() {
  const scope = items.filter(item => brand === '전체' || item.brand === brand);
  for (const [id,field,label] of [['line','line','전체 라인'],['rare','rare','전체 희귀판']]) {
    const select = $('#'+id);
    select.replaceChildren(new Option(label,''));
    const values = [...new Set(scope.map(item => item[field]).filter(Boolean))];
    const order = ['메인라인','실버','프리미엄','Elite 64','RLC','TH','STH','체이스'];
    const rank = value => order.includes(value) ? order.indexOf(value) : 99;
    values.sort((a,b)=>rank(a)-rank(b)||a.localeCompare(b,'ko'));
    for (const value of values) {
      const count = scope.filter(item => item[field] === value).length;
      select.add(new Option(value+' ('+count+'건)',value));
    }
    select.disabled = !values.length;
  }
}
function render() {
  renderWatch();
  const shop = $('#shop').value;
  const selected = items.filter(item => (brand === '전체' || item.brand === brand) && (!shop || item.shop === shop) && (!$('#line').value || item.line === $('#line').value) && (!$('#rare').value || item.rare === $('#rare').value));
  const order = $('#sort').value;
  selected.sort((a,b) => order === 'brand' ? a.brand.localeCompare(b.brand) || a.name.localeCompare(b.name,'ko') : order === 'low' ? a.price-b.price : b.price-a.price);
  $('#count').textContent = '확인된 재고 ' + selected.length + '건';
  grid.replaceChildren();
  for (const item of selected) {
    const card = document.createElement('article'), photo = document.createElement('img'), body = document.createElement('div');
    if (item.image) photo.src = item.image;
    photo.alt = item.name;
    photo.loading = 'lazy';
    const link = element('a',item.shop + '에서 보기');
    link.href = item.url;
    body.append(element('small',[item.brand,item.line,item.rare,item.delivery].filter(Boolean).join(' · ')),element('h2',item.name),element('strong',item.price.toLocaleString('ko-KR')+'원'),element('small','재고 확인 '+date(item.checked)),link);
    const preview = document.createElement('a');
    preview.className = 'photo-link';
    preview.href = item.url;
    preview.append(photo);
    if (item.image) card.append(preview);
    if (item.model) body.append(watchButton(item));
    card.append(body);
    grid.append(card);
  }
  if (!selected.length) grid.append(element('p','현재 표시할 재고가 없습니다.'));
  for (const button of document.querySelectorAll('nav button')) button.setAttribute('aria-pressed',String(button.textContent===brand));
}
async function start() {
  const response = await fetch('inventory.json',{cache:'no-cache'});
  if (!response.ok) throw new Error();
  const data = await response.json();
  readWatch();
  try {
    const history = await fetch('history.json',{cache:'no-cache'});
    if (!history.ok) throw new Error();
    const records = await history.json();
    if (records.at(-1)?.updated !== data.updated) throw new Error();
    frames = records;
  } catch { $('#watch-status').textContent = '주간 이력을 불러올 수 없습니다.'; }
  const expired = Date.now() - Date.parse(data.updated) > 8*86400000;
  stale = expired;
  viewingWatch = Object.keys(saved).length > 0;
  $('#watch-toggle').onclick = () => {viewingWatch = !viewingWatch; renderWatch()};
  items = expired ? [] : data.items.map(item => ({...item, line: classify(item), rare: item.rare || (/한정판|limited edition/i.test(item.name) ? "한정판 표기" : null)}));
  stamp.textContent = '최근 조사 '+date(data.updated)+' · '+data.shops.join(', ')+(expired?' · 갱신 지연으로 상품 표시를 중지했습니다.':'')+(data.issues.length?' · 일부 조회 실패: '+data.issues.join(', '):'');
  for (const label of ['전체','MINI GT','POP RACE','Hot Wheels']) {
    const button = element('button',label);
    button.onclick = () => {brand=label;populateFilters();render()};
    $('nav').append(button);
  }
  for (const shop of data.shops) {
    const count = items.filter(item => item.shop === shop).length;
    $('#shop').add(new Option(shop + ' (' + count + '건)', shop));
  }
  populateFilters();
  $('#line').onchange = render;
  $('#rare').onchange = render;
  $('#shop').onchange = render;
  $('#sort').onchange = render;
  render();
}
start().catch(()=>{stamp.textContent='재고 정보를 불러오지 못했습니다. 잠시 후 다시 확인해 주세요.';});

function mountDisplayAd() {
  const area = document.getElementById('display-ad');
  const {client, slot} = area.dataset;
  if (!/^ca-pub-[0-9]{16}$/.test(client) || !/^[0-9]{10}$/.test(slot)) return;
  const ad = document.createElement('ins');
  ad.className = 'adsbygoogle';
  ad.style.display = 'block';
  Object.assign(ad.dataset, {adClient: client, adSlot: slot, adFormat: 'auto', fullWidthResponsive: 'true'});
  area.querySelector('small').textContent = '광고';
  area.append(ad);
  const script = document.createElement('script');
  script.async = true;
  script.crossOrigin = 'anonymous';
  script.src = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=' + client;
  document.head.append(script);
  (window.adsbygoogle = window.adsbygoogle || []).push({});
}
mountDisplayAd();
