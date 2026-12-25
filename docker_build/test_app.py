import io
import unittest
from unittest import mock

from botocore.exceptions import ClientError, NoCredentialsError

import app as translator
from languages import DETECTABLE_NAMES, LANGUAGES


def client_error(code):
    return ClientError({"Error": {"Code": code, "Message": code}}, "Operation")


class TranslatorTestCase(unittest.TestCase):
    def setUp(self):
        translator.translate.cache_clear()
        translator.synthesize.cache_clear()
        translator.translate_limiter = translator.RateLimiter(limit=translator.TRANSLATE_LIMIT)
        translator.speech_limiter = translator.RateLimiter(limit=translator.SPEECH_LIMIT)
        self.translate = mock.patch.object(translator, "translate_client").start()
        self.polly = mock.patch.object(translator, "polly_client").start()
        self.addCleanup(mock.patch.stopall)
        self.client = translator.app.test_client()

    def post_translate(self, ip="203.0.113.1", **body):
        payload = {"text": "Good morning", "source": "auto", "target": "es"} | body
        return self.client.post("/api/translate", json=payload, headers={"X-Forwarded-For": ip})

    def post_speech(self, ip="203.0.113.1", **body):
        payload = {"text": "Buenos días", "lang": "es"} | body
        return self.client.post("/api/speech", json=payload, headers={"X-Forwarded-For": ip})


class PageTests(TranslatorTestCase):
    def test_index_lists_every_language(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        for code, lang in LANGUAGES.items():
            self.assertIn(f'value="{code}"', html)
            self.assertIn(lang.name, html)
        self.assertIn('<option value="auto" selected>', html)

    def test_security_headers(self):
        resp = self.client.get("/")
        csp = resp.headers["Content-Security-Policy"]
        self.assertIn("default-src 'self'", csp)
        self.assertIn("script-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertEqual(resp.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("max-age=", resp.headers["Strict-Transport-Security"])

    def test_no_third_party_assets(self):
        html = self.client.get("/").get_data(as_text=True)
        for attr in ('src="http', "src='http", 'href="http', "href='http"):
            self.assertNotIn(attr, html)

    def test_healthz(self):
        resp = self.client.get("/healthz")
        self.assertEqual((resp.status_code, resp.get_data(as_text=True)), (200, "ok"))


class TranslateTests(TranslatorTestCase):
    def test_auto_detect(self):
        self.translate.translate_text.return_value = {"TranslatedText": "Buenos días", "SourceLanguageCode": "en"}
        resp = self.post_translate()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json(), {
            "translation": "Buenos días", "target": "es", "source": "en", "source_name": "English",
        })
        self.translate.translate_text.assert_called_once_with(
            Text="Good morning", SourceLanguageCode="auto", TargetLanguageCode="es")

    def test_detected_language_we_cannot_speak_is_still_named(self):
        self.translate.translate_text.return_value = {"TranslatedText": "Good morning", "SourceLanguageCode": "uk"}
        data = self.post_translate(text="Доброго ранку", target="en").get_json()
        self.assertEqual(data["source_name"], "Ukrainian")

    def test_text_is_trimmed(self):
        self.translate.translate_text.return_value = {"TranslatedText": "Hola", "SourceLanguageCode": "en"}
        self.post_translate(text="  Hello \n")
        self.assertEqual(self.translate.translate_text.call_args.kwargs["Text"], "Hello")

    def test_same_language_skips_aws(self):
        data = self.post_translate(source="fr", target="fr", text="Bonjour").get_json()
        self.assertEqual(data["translation"], "Bonjour")
        self.translate.translate_text.assert_not_called()

    def test_repeat_requests_are_cached(self):
        self.translate.translate_text.return_value = {"TranslatedText": "Hola", "SourceLanguageCode": "en"}
        self.post_translate(text="Hello")
        self.post_translate(text="Hello")
        self.assertEqual(self.translate.translate_text.call_count, 1)

    def test_failures_are_not_cached(self):
        self.translate.translate_text.side_effect = [
            client_error("ThrottlingException"),
            {"TranslatedText": "Hola", "SourceLanguageCode": "en"},
        ]
        self.assertEqual(self.post_translate(text="Hello").status_code, 503)
        self.assertEqual(self.post_translate(text="Hello").status_code, 200)

    def test_validation(self):
        cases = {
            "empty": ({"text": "   "}, "Enter some text."),
            "too long": ({"text": "a" * (translator.MAX_CHARS + 1)}, "limited to 1,000"),
            "not a string": ({"text": 42}, "Enter some text."),
            "bad target": ({"target": "xx"}, "Unsupported language"),
            "auto target": ({"target": "auto"}, "Unsupported language"),
            "bad source": ({"source": "<script>"}, "Unsupported language"),
        }
        for name, (body, message) in cases.items():
            with self.subTest(name):
                resp = self.post_translate(**body)
                self.assertEqual(resp.status_code, 400)
                self.assertIn(message, resp.get_json()["error"])
        self.translate.translate_text.assert_not_called()

    def test_max_length_is_allowed(self):
        self.translate.translate_text.return_value = {"TranslatedText": "b", "SourceLanguageCode": "en"}
        self.assertEqual(self.post_translate(text="a" * translator.MAX_CHARS).status_code, 200)

    def test_rejects_non_json(self):
        resp = self.client.post("/api/translate", data="text=hi")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.get_json()["error"], "Expected a JSON object.")

    def test_aws_errors_map_to_friendly_messages(self):
        cases = {
            "DetectedLanguageLowConfidenceException": (422, "Pick it from the list"),
            "UnsupportedLanguagePairException": (400, "isn't supported"),
            "ThrottlingException": (503, "busy"),
            "AccessDeniedException": (502, "unavailable"),
        }
        for code, (status, message) in cases.items():
            with self.subTest(code):
                translator.translate.cache_clear()
                self.translate.translate_text.side_effect = client_error(code)
                resp = self.post_translate()
                self.assertEqual(resp.status_code, status)
                self.assertIn(message, resp.get_json()["error"])
                self.assertNotIn(code, resp.get_json()["error"])  # internals stay in the logs

    def test_missing_credentials_is_a_graceful_502(self):
        self.translate.translate_text.side_effect = NoCredentialsError()
        with self.assertLogs("translator", level="ERROR"):
            resp = self.post_translate()
        self.assertEqual(resp.status_code, 502)
        self.assertEqual(resp.get_json()["error"], "Translation is unavailable right now. Try again in a moment.")


class SpeechTests(TranslatorTestCase):
    def test_uses_the_target_languages_native_neural_voice(self):
        self.polly.synthesize_speech.return_value = {"AudioStream": io.BytesIO(b"ID3mp3")}
        resp = self.post_speech(text="こんにちは", lang="ja")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "audio/mpeg")
        self.assertEqual(resp.data, b"ID3mp3")
        self.polly.synthesize_speech.assert_called_once_with(
            Text="こんにちは", OutputFormat="mp3", Engine="neural", VoiceId="Kazuha", LanguageCode="ja-JP")

    def test_speech_is_cached(self):
        self.polly.synthesize_speech.side_effect = lambda **_: {"AudioStream": io.BytesIO(b"mp3")}
        self.post_speech()
        self.assertEqual(self.post_speech().data, b"mp3")
        self.assertEqual(self.polly.synthesize_speech.call_count, 1)

    def test_validation(self):
        for body in ({"lang": "xx"}, {"lang": "auto"}, {"text": ""}, {"text": "a" * (translator.MAX_SPEECH_CHARS + 1)}):
            with self.subTest(body):
                self.assertEqual(self.post_speech(**body).status_code, 400)
        self.polly.synthesize_speech.assert_not_called()

    def test_polly_failure(self):
        self.polly.synthesize_speech.side_effect = client_error("ServiceFailureException")
        with self.assertLogs("translator", level="ERROR"):
            resp = self.post_speech()
        self.assertEqual(resp.status_code, 503)


class RateLimitTests(TranslatorTestCase):
    def test_translate_limit_per_visitor(self):
        self.translate.translate_text.return_value = {"TranslatedText": "x", "SourceLanguageCode": "en"}
        for i in range(translator.TRANSLATE_LIMIT):
            self.assertEqual(self.post_translate(text=f"t{i}").status_code, 200)
        resp = self.post_translate(text="one more")
        self.assertEqual(resp.status_code, 429)
        self.assertGreaterEqual(int(resp.headers["Retry-After"]), 1)
        # A different visitor is unaffected.
        self.assertEqual(self.post_translate(ip="198.51.100.7", text="other").status_code, 200)

    def test_spoofed_forwarded_for_does_not_reset_the_limit(self):
        self.translate.translate_text.return_value = {"TranslatedText": "x", "SourceLanguageCode": "en"}
        for i in range(translator.TRANSLATE_LIMIT):
            self.post_translate(ip=f"10.0.0.{i}, 203.0.113.9", text=f"t{i}")
        # Varying the client-supplied part doesn't help: the address the load balancer appended is used.
        self.assertEqual(self.post_translate(ip="10.9.9.9, 203.0.113.9", text="again").status_code, 429)

    def test_speech_limit(self):
        self.polly.synthesize_speech.side_effect = lambda **_: {"AudioStream": io.BytesIO(b"mp3")}
        for i in range(translator.SPEECH_LIMIT):
            self.post_speech(text=f"s{i}")
        self.assertEqual(self.post_speech(text="again").status_code, 429)

    def test_window_slides(self):
        limiter = translator.RateLimiter(limit=2, window=60)
        with mock.patch.object(translator.time, "monotonic", side_effect=[0, 1, 2, 61]):
            self.assertEqual(limiter.retry_after("a"), 0)
            self.assertEqual(limiter.retry_after("a"), 0)
            self.assertGreater(limiter.retry_after("a"), 0)
            self.assertEqual(limiter.retry_after("a"), 0)  # the first hit has expired


class LanguageTableTests(unittest.TestCase):
    def test_every_language_has_a_distinct_voice(self):
        voices = [lang.voice for lang in LANGUAGES.values()]
        self.assertEqual(len(voices), len(set(voices)))

    def test_polly_codes_match_translate_codes(self):
        for code, lang in LANGUAGES.items():
            expected = {"zh": "cmn", "no": "nb"}.get(code, code)
            self.assertTrue(lang.polly_code.startswith(expected + "-"), code)

    def test_every_offered_language_can_be_named_when_detected(self):
        self.assertLessEqual(LANGUAGES.keys(), DETECTABLE_NAMES.keys())


if __name__ == "__main__":
    unittest.main()
