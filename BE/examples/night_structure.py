"""Night 대화의 처리 시점 검토용 예제. 모델 호출과 DB 저장은 하지 않는다."""
from dataclasses import dataclass, field
import re
import unicodedata

# dreamGapJudge.EMOTIONS와 같은 순서. 운영 연결 시 모델 초기화와 별개로 공유할 것.
LABELS = ("행복", "기대", "설렘", "편안", "불안", "분노", "슬픔", "피로", "놀람")
ALIASES = {
    "행복함": "행복", "피곤함": "피로", "화남": "분노", "편안함": "편안",
    "불안함": "불안", "긴장": "불안", "걱정": "불안", "초조": "불안",
}


def clean(value):
    return " ".join(unicodedata.normalize("NFC", value or "").split()) or None


@dataclass
class EventDraft:
    """한 사건의 임시 상태. 누적 응답 대신 변경된 필드만 전달한다."""
    values: dict = field(default_factory=dict)
    edited: set = field(default_factory=set)
    skipped: set = field(default_factory=set)
    asked: set = field(default_factory=set)

    def update(self, changes, *, user_edit=False):
        for key, value in changes.items():
            if user_edit:
                self.edited.add(key)  # 직접 지운 값도 보호한다.
            elif key in self.edited or key in self.skipped or not clean(value):
                continue
            self.values[key] = clean(value)

    def next_question(self):
        for key in ("situation", "relationship", "place", "time"):
            if key == "relationship" and not self.values.get("person"):
                continue
            if key not in self.asked | self.skipped | self.edited and not self.values.get(key):
                return key
        return None

    def finalize(self):
        raw = self.values.get("emotions")
        labels, unresolved = [], []
        for token in re.split(r"[,·/;]", raw or ""):
            phrase = clean(token)
            if not phrase:
                continue
            label = ALIASES.get(phrase, phrase)
            if label not in LABELS or (len(labels) >= 3 and label not in labels):
                unresolved.append(phrase)
            elif label not in labels:
                labels.append(label)
        return {**self.values, "emotion_labels": labels or None,
                "unresolved": unresolved, "edited": sorted(self.edited)}
