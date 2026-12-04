// WEB/을 dist/로 복사하고 미니앱에 필요한 차이만 덮어쓴다. 화면 코드는 WEB/ 한 곳에만 둔다.
import { cpSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { build } from "esbuild";

const API = "https://dreamdiary-h8zy.onrender.com";

// 토스 출시 체크리스트: 자체 뒤로가기와 토스 내비 뒤로가기 중복 금지, 자사 앱 설치 유도 금지.
// 공유는 intoss:// 스킴이 필요해 2단계에서 SDK로 붙인다.
// 무료 횟수와 광고는 ads.js가 관리하므로 웹의 "남은 해몽 N회"(#remaining)도 숨긴다.
const HIDE = `<style>.rk-back, .profile-link, #share-btn, #app-store-link, #remaining { display: none !important; }</style>\n</head>`;

// 찾을 문자열이 없으면 WEB/이 바뀐 것이다. 조용히 넘어가지 않고 빌드를 멈춘다.
function patch(file, pairs) {
  let text = readFileSync(file, "utf8");
  for (const [from, to] of pairs) {
    const found = from instanceof RegExp ? from.test(text) : text.includes(from);
    if (!found) {
      throw new Error(`${file}: 바꿀 문자열을 찾지 못했다: ${from}`);
    }
    text = text.replace(from, to);
  }
  writeFileSync(file, text);
}

rmSync("dist", { recursive: true, force: true });
cpSync("../WEB", "dist", { recursive: true });

// 토스 출시 체크리스트: 토스 로그인이 아닌 자사 로그인 금지. 링크를 숨겨도 주소로 열리므로 파일을 뺀다.
rmSync("dist/profile.html");
rmSync("dist/profile.js");

// 토스 출시 체크리스트: 사용자 식별키 발급. SDK를 import해야 해서 이 파일만 묶는다.
await build({ entryPoints: ["identity.js"], bundle: true, format: "iife", outfile: "dist/identity.js", define: { __API__: JSON.stringify(API) } });

// 광고 그룹 ID. 기본은 테스트 ID다(운영 ID로 테스트하면 제재 대상). 검수 번들만 AIT_ADS=live로 빌드한다.
const LIVE_ADS = process.env.AIT_ADS === "live";
const ADS = LIVE_ADS
  ? { banner: "ait.v2.live.0e151489495b4759", reward: "ait.v2.live.e40d78cf743a49e9" }
  : { banner: "ait-ad-test-banner-id", reward: "ait-ad-test-rewarded-id" };
console.log(`광고 ID: ${LIVE_ADS ? "운영" : "테스트"} (배너 ${ADS.banner}, 보상형 ${ADS.reward})`);
await build({
  entryPoints: ["ads.js"],
  bundle: true,
  format: "iife",
  outfile: "dist/ads.js",
  define: { __AD_BANNER__: JSON.stringify(ADS.banner), __AD_REWARD__: JSON.stringify(ADS.reward) },
});

// 식별키 스크립트는 각 화면의 스크립트보다 먼저 실행되어야 한다.
const identityFirst = (script) => {
  const tag = `<script src="${script}"></script>`;
  return [tag, `<script src="identity.js"></script>\n  ${tag}`];
};

const apiLine = [/^const API_BASE_URL = .*$/m, `const API_BASE_URL = "${API}";`];
patch("dist/app.js", [apiLine]);
patch("dist/ranking.js", [apiLine]);
// 도감 팝업은 미니앱 전용이라 WEB/이 아닌 이 폴더에 두고 홈 화면에만 붙인다. app.js 뒤에 실행되어야 한다.
cpSync("collection.js", "dist/collection.js");
cpSync("collection.css", "dist/collection.css");
cpSync("ads.css", "dist/ads.css");
cpSync("fonts", "dist/fonts", { recursive: true });
patch("dist/index.html", [
  ["</head>", HIDE],
  ["</head>", `<link rel="stylesheet" href="fonts/pretendard.css" />
<link rel="stylesheet" href="collection.css" />\n<link rel="stylesheet" href="ads.css" />\n</head>`],
  identityFirst("app.js"),
  [`<script src="app.js"></script>`, `<script src="app.js"></script>\n  <script src="collection.js"></script>`],
  // 광고는 app.js의 전역 함수를 쓰므로 그 뒤에 둔다.
  [`<script src="collection.js"></script>`, `<script src="collection.js"></script>\n  <script src="ads.js"></script>`],
]);
patch("dist/ranking.html", [["</head>", HIDE], identityFirst("ranking.js")]);
