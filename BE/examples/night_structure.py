"""Night 대화의 처리 시점 검토용 예제. 모델 호출과 DB 저장은 하지 않는다."""
from dataclasses import dataclass, field
from app.core.night_structure import classify, clean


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
        labels, unresolved = classify(raw)
        return {**self.values, "emotion_labels": labels or None,
                "unresolved": unresolved, "edited": sorted(self.edited)}
