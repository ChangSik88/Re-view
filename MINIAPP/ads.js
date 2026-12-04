// 미니앱 전용 광고. 해몽 결과 화면 맨 아래 배너와, 하루 무료 2회 뒤의 "광고 보고 한 번 더"(보상형).
// build.mjs가 esbuild로 묶어 dist에만 넣는다. WEB/(실제 웹)에는 광고가 없다.
// app.js, collection.js 다음에 실행된다. app.js의 전역 drawCard, lastDream, showExhaustedModal을 그대로 쓴다.
import { TossAds, loadFullScreenAd, showFullScreenAd } from "@apps-in-toss/web-framework";

const BANNER_ID = __AD_BANNER__; // build.mjs가 define으로 채운다. 기본은 테스트 ID다.
const REWARD_ID = __AD_REWARD__;
const FREE_PER_DAY = 2; // 광고 없이 보는 하루 횟수
const NO_AD_PER_DAY = 3; // 광고를 띄울 수 없을 때의 하루 상한. 서버 방문자 한도(VISITOR_DAILY_LIMIT)와 같다.
const LOAD_TIMEOUT_MS = 30000; // Android 5.266.0은 loaded가 유실될 수 있다. 이 시간이 지나면 실패로 본다.
const WAIT_READY_MS = 15000; // "광고 보기"를 눌렀을 때 로드가 끝나기를 기다리는 최대 시간
const COUNT_KEY = "adDreamCount";

const ASK_TITLE = "광고를 보고 해몽을 이어갈까요?";
const ASK_MESSAGE = "오늘 무료 해몽 2회를 모두 사용했어요.\n광고를 끝까지 보면 적은 꿈을 바로 풀이해 드려요.";
const FAIL_TITLE = "광고를 불러오지 못했어요";
const FAIL_MESSAGE = "잠시 뒤 다시 시도해 주세요.";

// ── 오늘(KST) 성공한 해몽 수. 서버는 앱 시작 때 남은 횟수를 주지 않으므로 이 기기에 둔다. ──
function todayKst() {
  return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

function readCount() {
  try {
    const saved = JSON.parse(localStorage.getItem(COUNT_KEY));
    return saved && saved.date === todayKst() ? saved.count : 0;
  } catch (e) {
    return 0;
  }
}

function addCount() {
  localStorage.setItem(COUNT_KEY, JSON.stringify({ date: todayKst(), count: readCount() + 1 }));
}

// ── 보상형 광고 ──
// idle, loading, ready, used(보여 줬거나 표시 실패, 다시 받아야 함), failed, unsupported
let reward = "idle";
let loadDone = Promise.resolve(); // 진행 중인 로드가 끝나면(성공, 실패, 시간 초과) 풀린다. 배너가 기다린다.
let stopLoad = null; // loadFullScreenAd가 돌려준 해제 함수
let credit = false; // 광고 보상을 받았고 아직 해몽이 성공하지 않았다

function rewardSupported() {
  try {
    return loadFullScreenAd.isSupported() && showFullScreenAd.isSupported();
  } catch (e) {
    return false;
  }
}

// 광고는 미리 받아 둔다(체크리스트: 재생 시점에 실시간으로 로딩하지 않는다). 시작할 때와 광고가 닫힌 직후에 부른다.
// 같은 광고 그룹은 한 번에 하나만 받는다.
function loadReward() {
  if (reward === "loading" || reward === "ready" || reward === "unsupported") return loadDone;
  if (!rewardSupported()) {
    reward = "unsupported";
    return loadDone;
  }
  if (stopLoad) stopLoad();
  reward = "loading";
  let release;
  loadDone = new Promise((resolve) => {
    release = resolve;
  });
  const timer = setTimeout(() => settle("failed"), LOAD_TIMEOUT_MS);
  function settle(next) {
    clearTimeout(timer);
    if (reward === "loading") reward = next;
    release();
  }
  try {
    stopLoad = loadFullScreenAd({
      options: { adGroupId: REWARD_ID },
      onEvent: (event) => {
        if (event.type !== "loaded") return;
        if (reward === "failed") reward = "ready"; // 시간 초과 뒤에 늦게 온 loaded도 받는다
        settle("ready");
      },
      onError: (error) => {
        console.warn("보상형 광고 로드 실패:", error);
        settle("failed");
      },
    });
  } catch (error) {
    console.warn("보상형 광고 로드 실패:", error);
    settle("failed");
  }
  return loadDone;
}

// ── 확인 창(ask, loading, failed). 모양은 app.js의 소진 창과 같은 클래스를 쓴다. ──
const ask = document.createElement("div");
ask.className = "modal";
ask.hidden = true;
// 고정 문자열이라 innerHTML을 써도 서버 값이 섞이지 않는다.
ask.innerHTML = `
  <div class="modal-content" role="dialog" aria-modal="true" aria-labelledby="ad-title" aria-describedby="ad-message">
    <h2 id="ad-title" class="modal-title"></h2>
    <p id="ad-message"></p>
    <div class="modal-actions">
      <button type="button" id="ad-close" class="btn-ghost">닫기</button>
      <button type="button" id="ad-watch" class="btn-fill">광고 보고 해몽하기</button>
    </div>
  </div>`;
document.body.append(ask);
const closeBtn = ask.querySelector("#ad-close");
const watchBtn = ask.querySelector("#ad-watch");
let askDream = "";
let askSeq = 0; // 확인 창을 닫으면 늘린다. 기다리던 중에 닫혔는지 알아보는 번호
let watching = false;
let adShowing = false;

function setAsk(mode) {
  const failed = mode === "failed";
  ask.querySelector("#ad-title").textContent = failed ? FAIL_TITLE : ASK_TITLE;
  ask.querySelector("#ad-message").textContent = failed ? FAIL_MESSAGE : ASK_MESSAGE;
  closeBtn.textContent = failed ? "확인" : "닫기";
  watchBtn.hidden = failed;
  watchBtn.disabled = mode === "loading";
  watchBtn.textContent = mode === "loading" ? "광고 준비 중..." : "광고 보고 해몽하기";
}

function openAsk(dream) {
  askDream = dream;
  setAsk("ask");
  ask.hidden = false;
}

function closeAsk() {
  askSeq += 1;
  ask.hidden = true;
  if (!adShowing) watching = false;
}

function startReading(dream) {
  lastDream = dream; // app.js 오류 안내 창의 "다시 시도"가 이 값을 쓴다
  document.getElementById("dream-input").value = dream;
  if (typeof resizeDreamInput === "function") resizeDreamInput();
  drawCard(dream);
}

// 광고를 띄울 수 없을 때. 오늘 3회 미만이면 광고 없이 해몽한다(서버 방문자 한도와 같은 수).
function adFailed(dream) {
  if (readCount() < NO_AD_PER_DAY) {
    closeAsk();
    startReading(dream);
  } else {
    setAsk("failed");
  }
}

async function watchAd(dream) {
  if (watching) return;
  watching = true;
  const mine = askSeq;
  setAsk("loading");
  if (reward !== "ready") {
    // 미리 받아 둔 광고가 없을 때만(로드 실패 뒤, dismissed가 안 오는 Android 5.255.0) 지금 받는다.
    if (reward !== "loading") loadReward();
    await Promise.race([loadDone, new Promise((resolve) => setTimeout(resolve, WAIT_READY_MS))]);
    if (mine !== askSeq) return; // 기다리는 동안 사용자가 닫았다
  }
  if (reward !== "ready") {
    watching = false;
    adFailed(dream);
    return;
  }
  reward = "used";
  adShowing = true;
  const failOnce = () => {
    if (!adShowing) return;
    adShowing = false;
    watching = false;
    adFailed(dream);
  };
  try {
    showFullScreenAd({
      options: { adGroupId: REWARD_ID },
      onEvent: (event) => {
        if (event.type === "show") closeAsk();
        if (event.type === "userEarnedReward") {
          credit = true;
          adShowing = false;
          watching = false;
          closeAsk();
          startReading(dream); // dismissed를 기다리지 않는다(Android 5.255.0은 dismissed가 안 온다)
        }
        if (event.type === "dismissed") {
          adShowing = false;
          watching = false;
          closeAsk();
          loadReward();
        }
        if (event.type === "failedToShow") failOnce();
      },
      onError: (error) => {
        console.warn("보상형 광고 표시 실패:", error);
        failOnce();
      },
    });
  } catch (error) {
    console.warn("보상형 광고 표시 실패:", error);
    failOnce();
  }
}

closeBtn.addEventListener("click", closeAsk);
watchBtn.addEventListener("click", () => watchAd(askDream));

// 제출을 app.js보다 먼저 받는다(document의 캡처 단계). 광고가 필요할 때만 막고 확인 창을 연다.
document.addEventListener(
  "submit",
  (event) => {
    if (event.target.id !== "interpret-form") return;
    const dream = document.getElementById("dream-input").value.trim();
    if (dream.length < 1 || dream.length > 500) return; // 길이 안내는 app.js가 한다
    const count = readCount();
    if (credit || count < FREE_PER_DAY) return; // 무료이거나 이미 광고를 본 시도
    if (reward === "unsupported" && count < NO_AD_PER_DAY) return; // 광고를 못 띄우는 환경은 3회까지 무료
    event.preventDefault();
    event.stopImmediatePropagation();
    if (reward === "unsupported") showExhaustedModal("visitor");
    else openAsk(dream);
  },
  true,
);

// 해몽이 성공할 때마다 app.js가 보낸다. 실패한 시도는 세지 않는다.
document.addEventListener("reading", () => {
  addCount();
  credit = false;
});

// ── 배너 ──
const dock = document.createElement("div");
dock.className = "ad-banner";
const slot = document.createElement("div");
slot.className = "ad-banner-slot";
dock.append(slot);
document.body.append(dock);

let bannerInit = false;
let bannerStarted = false;

function syncBannerHeight() {
  const height = dock.hidden ? 0 : Math.ceil(dock.getBoundingClientRect().height);
  if (height > 0) document.documentElement.style.setProperty("--ad-banner-h", `${height}px`);
  else document.documentElement.style.removeProperty("--ad-banner-h");
}

if (typeof ResizeObserver === "function") {
  new ResizeObserver(syncBannerHeight).observe(dock);
}

function bannerSupported() {
  try {
    return TossAds.initialize.isSupported() && TossAds.attachBanner.isSupported();
  } catch (e) {
    return false;
  }
}

function hideBanner(why, detail) {
  console.warn(`배너 숨김(${why}):`, detail);
  dock.hidden = true;
  syncBannerHeight();
}

// 결과 화면에 처음 들어갈 때 한 번 붙인다. 이후 갱신은 SDK가 한다.
async function showBanner() {
  if (bannerStarted || !bannerInit || !document.body.classList.contains("stage-done")) return;
  bannerStarted = true;
  // Android 5.266.0: 보상형 로드와 배너가 겹치면 보상형 loaded가 유실된다. 로드가 끝난 뒤 붙인다.
  await loadDone;
  if (!document.body.classList.contains("stage-done")) {
    bannerStarted = false;
    return;
  }
  try {
    TossAds.attachBanner(BANNER_ID, slot, {
      theme: "light", // 체크리스트: 미니앱은 라이트 모드
      variant: "card",
      callbacks: {
        onAdRendered: () => {
          dock.hidden = false;
          syncBannerHeight();
        },
        onNoFill: (payload) => hideBanner("no fill", payload),
        onAdFailedToRender: (payload) => hideBanner("렌더 실패", payload),
      },
    });
  } catch (error) {
    hideBanner("붙이기 실패", error);
  }
}

function initBanner() {
  if (!bannerSupported()) {
    dock.hidden = true;
    syncBannerHeight();
    return;
  }
  const ready = () => {
    bannerInit = true;
    showBanner();
  };
  try {
    TossAds.initialize({
      callbacks: {
        onInitialized: ready,
        onInitializationFailed: (error) => {
          // 같은 화면에서 두 번 부르면 이 오류가 난다. 이미 초기화된 것이므로 그대로 쓴다.
          if (String(error && error.message).includes("Already initialized")) ready();
          else hideBanner("초기화 실패", error);
        },
      },
    });
  } catch (error) {
    hideBanner("초기화 실패", error);
  }
}

new MutationObserver(() => {
  syncBannerHeight();
  showBanner();
}).observe(document.body, { attributes: true, attributeFilter: ["class"] });
window.addEventListener("pagehide", () => {
  if (!bannerStarted) return;
  try {
    TossAds.destroyAll();
  } catch (e) {
    // 떠나는 중이라 알릴 곳이 없다.
  }
});

// ── 시작 ──
loadReward();
initBanner();
