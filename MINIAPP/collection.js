// 미니앱 전용 도감 팝업(D1 목록, D2 상세, D3 빈 도감(안 모은 칸만), D4 실패)과 진입점. build.mjs가 dist에만 넣는다.
// app.js 다음에 실행되어 그쪽의 API_BASE_URL을 그대로 쓴다. 요청은 identity.js의 fetch가 Bearer를 붙인다.
(() => {
  const FETCH_TIMEOUT_MS = 30000; // 크론이 쉬는 시간의 Render 콜드 스타트를 감안한다.

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  // 아이콘은 고정 문자열이라 innerHTML을 써도 서버 값이 섞이지 않는다.
  const icon = (inner, size) => {
    const span = el("span", "col-icon");
    span.setAttribute("aria-hidden", "true");
    span.innerHTML = `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${inner}</svg>`;
    return span;
  };
  const ICON_X = '<path d="M6 6l12 12M18 6L6 18"/>';
  const ICON_BACK = '<path d="M15 5l-7 7 7 7"/>';
  const ICON_CARD = '<rect x="5" y="2.5" width="14" height="19" rx="3"/>';

  const iconButton = (inner, label, onClick) => {
    const btn = el("button", "col-icon-btn");
    btn.type = "button";
    btn.setAttribute("aria-label", label);
    btn.append(icon(inner, 20));
    btn.addEventListener("click", onClick);
    return btn;
  };

  const imageUrl = (path) => new URL(path, API_BASE_URL).href;

  // acquired_at은 UTC다. 한국은 DST가 없어 고정 +9시간으로 날짜를 만든다. 시간대 표기가 없으면 UTC로 본다.
  function formatDate(iso) {
    const hasZone = /[zZ]$|[+-]\d\d:?\d\d$/.test(iso);
    const kst = new Date(Date.parse(hasZone ? iso : `${iso}Z`) + 9 * 3600 * 1000);
    const pad = (n) => String(n).padStart(2, "0");
    return `${kst.getUTCFullYear()}.${pad(kst.getUTCMonth() + 1)}.${pad(kst.getUTCDate())}`;
  }

  // 모은 태그. null이면 아직 모른다(불러오기 실패). 결과 화면의 "새로 모였는지" 판단에만 쓴다.
  let acquired = null;
  let layer = null;
  let pop = null;
  let opener = null;
  let seq = 0; // 닫았다 다시 열 때 이전 응답을 버리기 위한 번호
  let listScroll = 0;

  async function fetchCollection() {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
    try {
      const res = await fetch(`${API_BASE_URL}/miniapp/collection`, { signal: controller.signal });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      acquired = new Set(data.items.map((c) => c.tag));
      return data;
    } finally {
      clearTimeout(timeout);
    }
  }

  // ── 팝업 뼈대 ──
  function open(from) {
    if (layer) return;
    opener = from;
    layer = el("div", "col-dim");
    pop = el("div", "col-pop");
    pop.setAttribute("role", "dialog");
    pop.setAttribute("aria-modal", "true");
    pop.setAttribute("aria-label", "도감");
    layer.append(pop);
    layer.addEventListener("click", (e) => {
      if (e.target === layer) close();
    });
    document.addEventListener("keydown", onKey);
    document.body.append(layer);
    load();
  }

  function close() {
    seq += 1;
    document.removeEventListener("keydown", onKey);
    layer.remove();
    layer = null;
    pop = null;
    if (opener) opener.focus();
  }

  function onKey(e) {
    if (e.key === "Escape") close();
  }

  const closeButton = () => iconButton(ICON_X, "닫기", close);

  function listHead(count) {
    const head = el("div", "col-head");
    head.append(el("h2", "col-title", "도감"));
    if (count) head.append(el("span", "col-count", count));
    head.append(closeButton());
    return head;
  }

  // ── D1, D3 ──
  async function load() {
    const mine = ++seq;
    pop.replaceChildren(listHead(), el("p", "col-state", "불러오는 중..."));
    try {
      const data = await fetchCollection();
      if (mine !== seq) return;
      listScroll = 0;
      showList(data);
    } catch (e) {
      if (mine !== seq) return;
      console.warn("도감 불러오기 실패:", e);
      showError();
    }
  }

  const backFace = () => el("span", "col-back");

  function cardCell(card, onOpen) {
    const cell = el(card ? "button" : "div", "col-card");
    const photo = el("span", "col-photo");
    if (card) {
      cell.type = "button";
      cell.setAttribute("aria-label", card.tag);
      cell.addEventListener("click", onOpen);
      const img = new Image();
      img.alt = "";
      img.loading = "lazy";
      img.src = imageUrl(card.image_url);
      img.addEventListener("error", () => { img.hidden = true; });
      photo.append(img);
      cell.append(photo, el("span", "col-name", card.tag));
    } else {
      cell.classList.add("is-empty");
      photo.append(backFace());
      cell.append(photo, el("span", "col-name", "???"));
    }
    return cell;
  }

  function showList(data) {
    const n = data.items.length;
    const bar = el("div", "col-bar");
    const fill = el("span");
    fill.style.width = `${data.total ? (n / data.total) * 100 : 0}%`;
    bar.append(fill);

    const scroll = el("div", "col-scroll");
    const grid = el("div", "col-grid");
    for (const card of data.items) grid.append(cardCell(card, () => {
      listScroll = scroll.scrollTop;
      showDetail(card, data);
    }));
    for (let i = n; i < data.total; i++) grid.append(cardCell(null));
    scroll.append(grid);

    pop.replaceChildren(listHead(`${n} / ${data.total}`), bar, scroll);
    scroll.scrollTop = listScroll;
  }

  // ── D2 ──
  function showDetail(card, data) {
    const head = el("div", "col-head");
    head.append(iconButton(ICON_BACK, "목록으로", () => showList(data)), closeButton());

    const photo = el("img", "col-big");
    photo.alt = card.tag;
    photo.src = imageUrl(card.image_url);

    const scroll = el("div", "col-scroll col-detail");
    scroll.append(
      photo,
      el("h3", "col-tag", card.tag),
      el("p", "col-def", card.definition),
      el("hr", "col-rule"),
      el("p", "col-explain", card.explanation),
    );

    const info = el("div", "col-info");
    info.append(el("span", "col-info-label", "처음 모은 날"), el("span", "col-info-value", formatDate(card.acquired_at)));

    pop.replaceChildren(head, scroll, info, el("p", "col-ai", "AI 생성 해몽과 그림"));
  }

  // ── D4 ──
  function showError() {
    const mini = el("span", "col-mini");
    mini.append(backFace());
    const retryBtn = el("button", "col-retry", "다시 시도");
    retryBtn.type = "button";
    retryBtn.addEventListener("click", load);
    const body = el("div", "col-center");
    body.append(mini, el("p", "col-fail", "도감을 불러오지 못했어요"), el("p", "col-fail-sub", "잠시 후 다시 시도해 주세요"), retryBtn);
    pop.replaceChildren(listHead(), body);
  }

  // ── 진입점 ──
  const entry = el("button", "col-entry");
  entry.type = "button";
  entry.append(icon(ICON_CARD, 14), document.createTextNode("카드 도감"));
  entry.addEventListener("click", () => open(entry));
  document.querySelector(".topbar-actions").prepend(entry);

  // 해몽 결과가 나올 때마다 app.js가 보낸다. 이미 알던 카드면 칩을 보여 주지 않는다.
  let chip = null;
  document.addEventListener("reading", (e) => {
    if (chip) chip.remove();
    chip = null;
    if (e.detail.interpretable === false) return;
    const tag = e.detail.tag;
    const isNew = acquired !== null && !acquired.has(tag);
    if (acquired) acquired.add(tag);
    if (!isNew) return;
    chip = el("button", "col-chip", "도감에 담겼어요, 보러 가기");
    chip.type = "button";
    chip.addEventListener("click", () => open(chip));
    document.getElementById("result").prepend(chip);
  });

  // 시작할 때 한 번 받아 둔다. 실패하면 acquired가 null이라 칩만 나오지 않는다.
  fetchCollection().catch((e) => console.warn("도감 초기 로딩 실패:", e));
})();
