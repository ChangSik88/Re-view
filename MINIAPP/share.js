// 결과 카드 공유. 토스 SDK에는 이미지 공유 API가 없어(Share.sendMessage는 텍스트만) 이미지는 기기에 저장하고,
// 공유 시트에는 문구와 intoss:// 링크를 띄운다. WEB/app.js의 share()가 window.miniappShare를 찾아 부른다.
import { File as TossFile, Share } from "@apps-in-toss/web-framework";

const APP_PATH = "intoss://kim-chang-sik-dream/";
const TOAST_MS = 1800;

// 저장은 시스템 안내가 없어 웹 토스트로 알린다. 공유 시트가 가리기 전에 읽을 시간을 준다.
function showSavedToast() {
  const el = document.createElement("div");
  el.setAttribute("role", "status");
  el.textContent = "카드 이미지를 사진첩에 저장했어요.\n카톡이나 인스타에 올려 주세요.";
  el.style.cssText =
    "position:fixed;left:50%;bottom:48px;transform:translateX(-50%);z-index:9999;max-width:88vw;" +
    "padding:14px 20px;border-radius:14px;background:rgba(31,27,46,.92);color:#fff;" +
    "font-size:14px;line-height:1.5;text-align:center;white-space:pre-line;";
  document.body.appendChild(el);
  setTimeout(() => el.remove(), TOAST_MS + 400);
  return new Promise((resolve) => setTimeout(resolve, TOAST_MS));
}

window.miniappShare = async ({ base64, tag }) => {
  let saved = false;
  try {
    // 앱 버전이 낮으면 SDK가 경고만 남기고 아무것도 하지 않는다(실패로 잡히지 않아 안내가 뜰 수 있다).
    await TossFile.saveBase64({ data: base64, fileName: "dream-card.png", mimeType: "image/png" });
    saved = true;
  } catch (e) {
    console.warn("카드 이미지 저장 실패:", e);
  }
  if (saved) await showSavedToast();
  const link = await Share.createLink({ path: APP_PATH });
  await Share.sendMessage({ message: `오늘 내 꿈의 태그는 "${tag}"\n토스에서 창식이의꿈 검색\n${link}` });
};
