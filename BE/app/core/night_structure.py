import re
import unicodedata

LABELS = ("행복", "기대", "설렘", "편안", "불안", "분노", "슬픔", "피로", "놀람")
ALIASES = {
    "행복함": "행복", "피곤함": "피로", "화남": "분노", "편안함": "편안",
    "불안함": "불안", "긴장": "불안", "걱정": "불안", "초조": "불안",
}


def clean(value):
    return " ".join(unicodedata.normalize("NFC", value or "").split()) or None


def classify(raw):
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
    return labels or None, unresolved
