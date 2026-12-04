// 토스 사용자 식별키를 WEB/app.js의 방문자 ID 자리에 넣는다. build.mjs가 묶어서 app.js보다 먼저 실행한다.
// 실패하거나 지원되지 않으면 아무것도 저장하지 않아 app.js의 임의 UUID가 그대로 쓰인다.
// 위 값은 하루 횟수 카운터 키로만 쓴다. 사용자 데이터(도감, 포인트)에는 쓰지 않는다.
// 그쪽은 User.createAnonymousKeyAuthCode()의 일회용 코드를 서버가 토스에 교환해 검증한 뒤 준 토큰(miniappToken)을 쓴다.
import { User } from "@apps-in-toss/web-framework";

const STORAGE_KEY = "demoVisitorId";
const HEADER = "X-Demo-Visitor-Id";
const WAIT_MS = 2000; // SDK 브리지에는 시간 제한이 없다.
const TOKEN_KEY = "miniappToken";
const API = __API__; // build.mjs가 esbuild define으로 채운다.

async function saveAnonymousKey() {
  try {
    const { hash } = await User.getAnonymousKey();
    // 서버가 100자에서 자르고, 헤더에 못 넣는 문자가 있으면 fetch가 실패한다.
    if (!/^[\x21-\x7e]{1,100}$/.test(hash)) {
      console.warn("식별키를 헤더에 쓸 수 없는 형식:", hash.length);
      return;
    }
    localStorage.setItem(STORAGE_KEY, hash);
  } catch (e) {
    console.warn("식별키 발급 실패:", e);
  }
}

// 서버에 인가 코드를 보내 검증된 토큰을 받아 둔다. 코드는 일회용(5분)이라 저장하지 않고 바로 보낸다.
// 실패하면 토큰이 없을 뿐이고, 해몽 자체는 위 방문자 ID로 계속 동작한다(도감과 포인트만 건너뛴다).
async function issueMiniappToken() {
  try {
    const { code } = await User.createAnonymousKeyAuthCode();
    const res = await fetch(`${API}/miniapp/session`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const { token } = await res.json();
    localStorage.setItem(TOKEN_KEY, token);
    return token;
  } catch (e) {
    console.warn("미니앱 토큰 발급 실패:", e);
    return null;
  }
}
let tokenReady = issueMiniappToken();

// 만료 직전(1분 전)이거나 읽을 수 없으면 쓰지 않는다. 서버(JWT 7일)는 만료된 토큰을 조용히 무시한다.
function isUsable(token) {
  try {
    const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(atob(part)).exp * 1000 > Date.now() + 60000;
  } catch (e) {
    return false;
  }
}

// 이번 실행에서 받은 토큰이 우선이고, 발급이 늦거나 실패하면 저장된 토큰이 유효할 때만 쓴다.
async function currentToken() {
  const fresh = await Promise.race([tokenReady, new Promise((resolve) => setTimeout(() => resolve(null), WAIT_MS))]);
  if (fresh) return fresh;
  const saved = localStorage.getItem(TOKEN_KEY);
  return saved && isUsable(saved) ? saved : null;
}

const ready = Promise.race([
  saveAnonymousKey(),
  new Promise((resolve) => setTimeout(resolve, WAIT_MS)),
]);

// 식별키가 오기 전에 해몽을 누르면 app.js가 UUID를 이미 헤더에 담은 상태라, 보내기 직전에 다시 읽는다.
const originalFetch = window.fetch;
const withToken = async (input, init, token) => {
  const headers = new Headers(init?.headers);
  headers.set("Authorization", `Bearer ${token}`);
  headers.set("X-Miniapp-Ads", "1");
  return originalFetch(input, { ...init, headers });
};

window.fetch = async (input, init) => {
  if (init?.headers?.[HEADER]) {
    await ready;
    init.headers[HEADER] = localStorage.getItem(STORAGE_KEY);
  }
  const url = typeof input === "string" ? input : input.url;
  // 우리 API 호출에만 토큰을 붙인다(세션 발급 자신과 외부 호출은 제외).
  if (!url.startsWith(API) || url.startsWith(`${API}/miniapp/session`)) return originalFetch(input, init);

  const token = await currentToken();
  if (!token) return originalFetch(input, init);
  const res = await withToken(input, init, token);
  if (res.status !== 401) return res;
  // 서버가 토큰을 거절했다(만료, 서명 변경 등). 새로 받아 한 번만 다시 보낸다.
  localStorage.removeItem(TOKEN_KEY);
  tokenReady = issueMiniappToken();
  const retried = await tokenReady;
  return retried ? withToken(input, init, retried) : res;
};
