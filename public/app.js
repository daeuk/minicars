const $ = selector => document.querySelector(selector);
const stamp = $('#stamp'), grid = $('#grid');
const date = iso => new Intl.DateTimeFormat('ko-KR',{dateStyle:'medium',timeZone:'Asia/Seoul'}).format(new Date(iso));
let brand = '전체', items = [];
function setView(view) {
  grid.classList.toggle('thumbnails', view === 'thumbnail');
  for (const button of document.querySelectorAll('[data-view]')) {
    button.setAttribute('aria-pressed', String(button.dataset.view === view));
  }
}
for (const button of document.querySelectorAll('[data-view]')) {
  button.onclick = () => setView(button.dataset.view);
}
function element(tag, value) {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}
function render() {
  const selected = items.filter(item => brand === '전체' || item.brand === brand);
  const order = $('#sort').value;
  selected.sort((a,b) => order === 'brand' ? a.brand.localeCompare(b.brand) || a.name.localeCompare(b.name,'ko') : order === 'low' ? a.price-b.price : b.price-a.price);
  $('#count').textContent = '확인된 재고 ' + selected.length + '건';
  grid.replaceChildren();
  for (const item of selected) {
    const card = document.createElement('article'), photo = document.createElement('img'), body = document.createElement('div');
    photo.src = item.image;
    photo.alt = item.name;
    photo.loading = 'lazy';
    const link = element('a',item.shop + '에서 보기');
    link.href = item.url;
    body.append(element('small',[item.brand,item.line,item.rare].filter(Boolean).join(' · ')),element('h2',item.name),element('strong',item.price.toLocaleString('ko-KR')+'원'),element('small','재고 확인 '+date(item.checked)),link);
    const preview = document.createElement('a');
    preview.className = 'photo-link';
    preview.href = item.url;
    preview.append(photo);
    card.append(preview,body);
    grid.append(card);
  }
  if (!selected.length) grid.append(element('p','현재 표시할 재고가 없습니다.'));
  for (const button of document.querySelectorAll('nav button')) button.setAttribute('aria-pressed',String(button.textContent===brand));
}
async function start() {
  const response = await fetch('inventory.json',{cache:'no-cache'});
  if (!response.ok) throw new Error();
  const data = await response.json();
  const expired = Date.now() - Date.parse(data.updated) > 8*86400000;
  items = expired ? [] : data.items;
  stamp.textContent = '최근 조사 '+date(data.updated)+' · '+data.shops.join(', ')+(expired?' · 갱신 지연으로 상품 표시를 중지했습니다.':'')+(data.issues.length?' · 일부 조회 실패: '+data.issues.join(', '):'');
  for (const label of ['전체','MINI GT','POP RACE','Hot Wheels']) {
    const button = element('button',label);
    button.onclick = () => {brand=label;render()};
    $('nav').append(button);
  }
  $('#sort').onchange = render;
  render();
}
start().catch(()=>{stamp.textContent='재고 정보를 불러오지 못했습니다. 잠시 후 다시 확인해 주세요.';});
