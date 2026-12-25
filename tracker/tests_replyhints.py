from django.test import SimpleTestCase

from tracker.services.replyhints import classify


class Classify(SimpleTestCase):
    def test_plain_replies(self):
        for text, expected in (
            ("Unfortunately, we will not be moving forward with your application.", "Rejected"),
            ("Thank you for interviewing. We’ve decided to proceed with other candidates.", "Rejected"),
            ("We regret to say the position has been filled.", "Rejected"),
            ("We would like to invite you to a technical interview.", "Interview"),
            ("I'd love to set up a quick call about the role. Could you share your availability?", "Interview"),
            ("We are pleased to offer you the position of Engineer.", "Offer"),
        ):
            with self.subTest(text=text):
                self.assertEqual(classify(text), expected)

    def test_anything_unclear_says_nothing(self):
        for text in (
            "Thank you for applying. We will review your application and be in touch if there is a match.",
            "If selected, you may be invited to interview.",
            "Our offices are closed on Friday.",
            "Unfortunately the call link changed, here is the new one.",
            "We offer a competitive salary and benefits.",
            "",
        ):
            with self.subTest(text=text):
                self.assertIsNone(classify(text))
