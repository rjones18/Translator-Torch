import json
import logging
import os
import threading
import time
from collections import defaultdict, deque
from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from flask import Flask, Response, g, jsonify, render_template, request

from languages import DETECTABLE_NAMES, LANGUAGES

app = Flask(__name__)
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper(), format="%(message)s")
log = logging.getLogger("translator")

# Set by Terraform to the deployed commit. Appended to static URLs so browsers fetch fresh
# files after each deploy, and shown in the footer so the pipeline can verify the release.
APP_VERSION = os.environ.get("APP_VERSION", "dev")
REGION = os.environ.get("AWS_REGION", "us-east-1")

# Amazon Translate accepts 10,000 bytes per request; 1,000 characters stays well under that
# for every script and keeps each request (and the bill) small.
MAX_CHARS = 1000
# Polly's limit per request. Translations can be longer than their source text.
MAX_SPEECH_CHARS = 3000

_aws_config = Config(connect_timeout=3, read_timeout=10, retries={"mode": "standard", "max_attempts": 3})
translate_client = boto3.client("translate", region_name=REGION, config=_aws_config)
polly_client = boto3.client("polly", region_name=REGION, config=_aws_config)

CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "media-src 'self' blob:",
    "connect-src 'self'",
    "frame-ancestors 'none'",
    "base-uri 'none'",
    "form-action 'self'",
])


class RateLimiter:
    """Sliding-window limit per visitor, per instance. Protects the AWS bill from scripts."""

    def __init__(self, limit: int, window: float = 60.0):
        self.limit, self.window = limit, window
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def retry_after(self, key: str) -> int:
        """Records a hit and returns 0, or the seconds to wait if the visitor is over the limit."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(1, int(self.window - (now - hits[0])) + 1)
            hits.append(now)
            if len(self._hits) > 10_000:  # forget idle visitors so memory stays bounded
                for k in [k for k, v in self._hits.items() if not v]:
                    del self._hits[k]
            return 0


# Translate-as-you-type sends a request per pause in typing, so translations get more headroom.
TRANSLATE_LIMIT, SPEECH_LIMIT = 60, 20
translate_limiter = RateLimiter(limit=TRANSLATE_LIMIT)
speech_limiter = RateLimiter(limit=SPEECH_LIMIT)


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


# Translate/Polly error codes that are the visitor's to fix, mapped to what we tell them.
CLIENT_ERRORS = {
    "DetectedLanguageLowConfidenceException": (422, "Couldn't tell which language that is. Pick it from the list."),
    "UnsupportedLanguagePairException": (400, "That language pair isn't supported."),
    "TextSizeLimitExceededException": (400, "That text is too long."),
    "TextLengthExceededException": (400, "That text is too long to read aloud."),
}
BUSY_ERRORS = {"ThrottlingException", "TooManyRequestsException", "LimitExceededException", "ServiceFailureException"}


def _aws_error(exc: Exception, action: str) -> ApiError:
    if isinstance(exc, ClientError):
        code = exc.response.get("Error", {}).get("Code", "")
        if code in CLIENT_ERRORS:
            return ApiError(*CLIENT_ERRORS[code])
        log.error(json.dumps({"severity": "ERROR", "message": f"{action} failed", "code": code}))
        if code in BUSY_ERRORS:
            return ApiError(503, "The service is busy. Try again in a moment.")
    else:
        log.error(json.dumps({"severity": "ERROR", "message": f"{action} failed", "error": type(exc).__name__}))
    return ApiError(502, f"{action} is unavailable right now. Try again in a moment.")


@lru_cache(maxsize=512)
def translate(text: str, source: str, target: str) -> tuple[str, str]:
    """Returns (translated text, source language code). Failures are not cached."""
    if source == target:
        return text, source
    try:
        resp = translate_client.translate_text(Text=text, SourceLanguageCode=source, TargetLanguageCode=target)
    except (ClientError, BotoCoreError) as exc:
        raise _aws_error(exc, "Translation") from exc
    return resp["TranslatedText"], resp["SourceLanguageCode"]


@lru_cache(maxsize=128)
def synthesize(text: str, lang: str) -> bytes:
    voice = LANGUAGES[lang]
    try:
        resp = polly_client.synthesize_speech(
            Text=text, OutputFormat="mp3", Engine="neural",
            VoiceId=voice.voice, LanguageCode=voice.polly_code,
        )
        return resp["AudioStream"].read()
    except (ClientError, BotoCoreError) as exc:
        raise _aws_error(exc, "Speech") from exc


def _client_ip() -> str:
    # The load balancer appends the caller's address to X-Forwarded-For, after anything the client
    # sent itself, so only the last entry can be trusted.
    forwarded = request.headers.get("X-Forwarded-For", "")
    return forwarded.split(",")[-1].strip() or request.remote_addr or "unknown"


def _rate_limit(limiter: RateLimiter) -> None:
    wait = limiter.retry_after(_client_ip())
    if wait:
        g.retry_after = wait
        raise ApiError(429, f"Too many requests. Try again in {wait} seconds.")


def _json_body() -> dict:
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "Expected a JSON object.")
    return body


def _text(body: dict, limit: int) -> str:
    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ApiError(400, "Enter some text.")
    text = text.strip()
    if len(text) > limit:
        raise ApiError(400, f"Text is limited to {limit:,} characters.")
    return text


def _language(body: dict, field: str, allow_auto: bool = False) -> str:
    code = body.get(field)
    if allow_auto and code == "auto":
        return code
    if code not in LANGUAGES:
        raise ApiError(400, f"Unsupported language: {code!r}.")
    return code


@app.errorhandler(ApiError)
def api_error(exc: ApiError):
    resp = jsonify(error=exc.message)
    resp.status_code = exc.status
    if exc.status == 429:
        resp.headers["Retry-After"] = str(g.get("retry_after", 60))
    return resp


@app.before_request
def start_timer():
    g.start = time.perf_counter()


@app.after_request
def finish(resp):
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.path != "/healthz":
        log.info(json.dumps({
            "severity": "WARNING" if resp.status_code >= 400 else "INFO",
            "method": request.method, "path": request.path, "status": resp.status_code,
            "latency_ms": round((time.perf_counter() - g.get("start", time.perf_counter())) * 1000, 1),
        }))
    return resp


@app.context_processor
def inject_globals():
    return {"app_version": APP_VERSION}


@app.get("/")
def index():
    languages = sorted(LANGUAGES.items(), key=lambda kv: kv[1].name)
    return render_template("index.html", languages=languages, max_chars=MAX_CHARS)


@app.post("/api/translate")
def api_translate():
    _rate_limit(translate_limiter)
    body = _json_body()
    text = _text(body, MAX_CHARS)
    source = _language(body, "source", allow_auto=True)
    target = _language(body, "target")
    translation, detected = translate(text, source, target)
    return jsonify(
        translation=translation, target=target, source=detected,
        source_name=DETECTABLE_NAMES.get(detected, detected),
    )


@app.post("/api/speech")
def api_speech():
    _rate_limit(speech_limiter)
    body = _json_body()
    text = _text(body, MAX_SPEECH_CHARS)
    lang = _language(body, "lang")
    resp = Response(synthesize(text, lang), mimetype="audio/mpeg")
    resp.headers["Cache-Control"] = "private, max-age=3600"
    return resp


@app.get("/healthz")
def healthz():
    return "ok"


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5006)))
