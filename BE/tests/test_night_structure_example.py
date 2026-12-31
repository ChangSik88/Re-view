import unittest

from examples.night_structure import EventDraft


class TimingTest(unittest.TestCase):
    def test_edit_and_clear_survive_later_extraction(self):
        event = EventDraft()
        event.update({"person": "민수", "place": "학교"})
        event.update({"person": "지수", "place": None}, user_edit=True)
        event.update({"person": "민수", "place": "학교"})
        self.assertEqual(event.values, {"person": "지수", "place": None})

    def test_question_does_not_repeat_or_cross_events(self):
        first, second = EventDraft(), EventDraft()
        first.update({"situation": "다툼", "person": "민수"})
        self.assertEqual(first.next_question(), "relationship")
        first.asked.add("relationship")
        first.skipped.add("place")
        self.assertEqual(first.next_question(), "time")
        self.assertEqual(second.next_question(), "situation")
        self.assertIsNone(second.finalize()["emotion_labels"])

    def test_only_finalize_maps_labels(self):
        event = EventDraft()
        event.update({"emotions": "  걱정, 긴장, 피곤함, 속상함  "})
        self.assertNotIn("emotion_labels", event.values)
        result = event.finalize()
        self.assertEqual(result["emotion_labels"], ["불안", "피로"])
        self.assertEqual(result["unresolved"], ["속상함"])
        self.assertEqual(result["emotions"], "걱정, 긴장, 피곤함, 속상함")

    def test_no_fallback_for_unknown_or_negated_emotion(self):
        for raw in (None, "", "불안하지 않음", "친구가 화났어"):
            event = EventDraft()
            event.update({"emotions": raw})
            self.assertIsNone(event.finalize()["emotion_labels"])
