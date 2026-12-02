// 결과 카드 공유. 토스 SDK에는 이미지 공유 API가 없어(Share.sendMessage는 텍스트만) 이미지는 기기에 저장하고,
// 공유 시트에는 문구와 intoss:// 링크를 띄운다. WEB/app.js의 share()가 window.miniappShare를 찾아 부른다.
import { File as TossFile, Share } from "@apps-in-toss/web-framework";

const APP_PATH = "intoss://kim-chang-sik-dream/";

window.miniappShare = async ({ base64, tag }) => {
  try {
    // 앱 버전이 낮으면 SDK가 경고만 남기고 아무것도 하지 않는다. 공유는 계속한다.
    await TossFile.saveBase64({ data: base64, fileName: "dream-card.png", mimeType: "image/png" });
  } catch (e) {
    console.warn("카드 이미지 저장 실패:", e);
  }
  const link = await Share.createLink({ path: APP_PATH });
  await Share.sendMessage({ message: `오늘 내 꿈의 태그는 "${tag}"\n토스에서 창식이의꿈 검색\n${link}` });
};
