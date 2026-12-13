"""Client tests against a mocked transport — no network, no extra dependencies."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from lingolix import (
    AsyncLingolix,
    AuthenticationError,
    InvalidAudioError,
    Lingolix,
    QuotaExceededError,
    RateLimitError,
    ServiceUnavailableError,
)

KEY = "lx_test_key"

# A real-shaped response, plus v3's `pitch` and a field the backend might add later.
OK_BODY = {
    "text": "Guten Morgen",
    "speaking_rate": 3.5,
    "accuracy": 0.87,
    "completeness": 1.0,
    "future_field": "ignored",
    "words": [
        {
            "text": "Guten",
            "accuracy": 0.9,
            "completeness": 1.0,
            "start_ms": 0.0,
            "end_ms": 400.0,
            "char_start": 0,
            "char_end": 5,
            "syllables": [
                {
                    "text": "Gu",
                    "expected_ipa": "ɡuː",
                    "detected_ipa": "ɡu",
                    "accuracy": 0.92,
                    "completeness": 1.0,
                    "pitch": "high",
                    "duration_ms": 200.0,
                    "start_ms": 0.0,
                    "end_ms": 200.0,
                    "is_missing": False,
                    "is_extra": False,
                    "future_field": "ignored",
                }
            ],
        }
    ],
}

# As the API sends it: {"error": {"code", "message", "path", "method"}}
QUOTA_BODY = {
    "error": {"code": "HTTP_402", "message": {
        "error": "quota_exceeded",
        "message": "Monthly quota exhausted.",
        "quota_percentage": 100.0,
        "remaining_minutes": 0.0,
        "plan": "free",
        "upgrade_url": "https://lingolix.com/api-portal/pricing",
    }}
}


def make_client(handler, *, cls=Lingolix):
    """Build a client whose HTTP layer is `handler` instead of the network."""
    client = cls(KEY)
    transport = httpx.MockTransport(handler)
    inner = client._client
    client._client = type(inner)(
        base_url=inner.base_url, headers=inner.headers, transport=transport
    )
    return client


def test_request_shape():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.content.decode("utf-8", "replace")
        return httpx.Response(200, json=OK_BODY)

    with make_client(handler) as client:
        client.check(b"RIFFfake", sentence="Guten Morgen", language="de")

    assert seen["url"] == "https://api.lingolix.com/api/pronunciation/v4/check"
    assert seen["auth"] == f"Bearer {KEY}"
    assert 'name="speechdata"' in seen["body"]
    assert 'name="sentence"' in seen["body"] and "Guten Morgen" in seen["body"]
    assert 'name="language_code"' in seen["body"] and "de" in seen["body"]


def test_sentence_omitted_when_none():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content.decode("utf-8", "replace")
        return httpx.Response(200, json=OK_BODY)

    with make_client(handler) as client:
        client.check(b"RIFFfake", language="de")

    assert 'name="sentence"' not in seen["body"]
    assert 'name="language_code"' in seen["body"]


def test_parses_nested_result_and_ignores_unknown_fields():
    with make_client(lambda r: httpx.Response(200, json=OK_BODY)) as client:
        result = client.check(b"RIFFfake", sentence="Guten Morgen", language="de")

    assert result.accuracy == 0.87
    assert result.text == "Guten Morgen"
    assert result.words[0].text == "Guten"
    syllable = result.words[0].syllables[0]
    assert syllable.expected_ipa == "ɡuː"
    assert not hasattr(syllable, "pitch")  # v4 has none; a v3 one is dropped
    assert syllable.is_missing is False


def test_fluency_fields_and_overall_from_an_older_api():
    new = {**OK_BODY, "overall": 0.9, "fluency": 1.0, "target_speaking_rate": 3.0,
           "model_version": "2026-11"}  # fmt: skip
    new["words"] = [{**OK_BODY["words"][0], "hesitation_ms": 820.0, "is_error": True}]
    with make_client(lambda r: httpx.Response(200, json=new)) as client:
        result = client.check(b"RIFFfake", sentence="Guten Morgen", language="de")
    assert (result.overall, result.fluency, result.target_speaking_rate) == (0.9, 1.0, 3.0)
    assert (result.words[0].hesitation_ms, result.words[0].is_error) == (820.0, True)
    assert result.model_version == "2026-11"
    with make_client(lambda r: httpx.Response(200, json=OK_BODY)) as client:
        old = client.check(b"RIFFfake", sentence="Guten Morgen", language="de")
    assert (old.overall, old.fluency, old.words[0].hesitation_ms) == (0.87, None, None)
    assert old.words[0].is_error is None


def test_quota_error_exposes_upgrade_url():
    handler = lambda r: httpx.Response(402, json=QUOTA_BODY)  # noqa: E731
    with make_client(handler) as client:
        with pytest.raises(QuotaExceededError) as excinfo:
            client.check(b"RIFFfake", language="de")

    err = excinfo.value
    assert err.status == 402
    assert err.message == "Monthly quota exhausted."
    assert err.plan == "free"
    assert err.upgrade_url == "https://lingolix.com/api-portal/pricing"
    assert "quota" in str(err).lower()


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, AuthenticationError),
        (400, InvalidAudioError),
        (503, ServiceUnavailableError),
    ],
)
def test_string_detail_errors(status, expected):
    handler = lambda r: httpx.Response(status, json={"detail": "nope"})  # noqa: E731
    with make_client(handler) as client:
        with pytest.raises(expected, match="nope"):
            client.check(b"RIFFfake", language="de")


def test_oversized_audio_rejected_before_request():
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("request should not have been sent")

    with make_client(handler) as client:
        with pytest.raises(InvalidAudioError, match="10 MiB limit"):
            client.check(b"x" * (10 * 1024 * 1024 + 1), language="de")


def test_missing_api_key(monkeypatch):
    monkeypatch.delenv("LINGOLIX_API_KEY", raising=False)
    with pytest.raises(Exception, match="LINGOLIX_API_KEY"):
        Lingolix()


def test_file_path_upload(tmp_path):
    path = tmp_path / "sample.wav"
    path.write_bytes(b"RIFFfake")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content.decode("utf-8", "replace")
        return httpx.Response(200, json=OK_BODY)

    with make_client(handler) as client:
        client.check(path, language="ja")

    assert "sample.wav" in seen["body"]
    assert "RIFFfake" in seen["body"]


def test_async_client():
    async def run():
        client = make_client(lambda r: httpx.Response(200, json=OK_BODY), cls=AsyncLingolix)
        async with client:
            return await client.check(b"RIFFfake", sentence="Guten Morgen", language="de")

    result = asyncio.run(run())
    assert result.accuracy == 0.87
    assert result.words[0].syllables[0].text == "Gu"


def test_async_quota_error():
    async def run():
        client = make_client(
            lambda r: httpx.Response(402, json=QUOTA_BODY), cls=AsyncLingolix
        )
        async with client:
            await client.check(b"RIFFfake", language="de")

    with pytest.raises(QuotaExceededError):
        asyncio.run(run())


def test_reading_and_prosody():
    zh = {**OK_BODY, "text": "好"}
    zh["words"] = [{**OK_BODY["words"][0], "text": "好", "syllables": [{
        **OK_BODY["words"][0]["syllables"][0], "text": "好", "reading": "hǎo",
        "prosody": {"kind": "tone", "expected": "3", "heard": "2", "score": 0.1, "is_error": True},
    }]}]  # fmt: skip
    with make_client(lambda r: httpx.Response(200, json=zh)) as client:
        syllable = client.check(b"RIFFfake", sentence="好", language="zh").words[0].syllables[0]
    assert syllable.reading == "hǎo"
    p = syllable.prosody
    assert (p.kind, p.heard, p.is_error) == ("tone", "2", True)
    with make_client(lambda r: httpx.Response(200, json=OK_BODY)) as client:
        old = client.check(b"RIFFfake", sentence="Guten Morgen", language="de")
    assert (old.words[0].reading, old.words[0].syllables[0].prosody) == (None, None)


def test_rate_limit_error_carries_retry_after():
    body = {"error": {"code": "HTTP_429", "message": "Rate limit exceeded (20 per 1 second)."}}
    handler = lambda r: httpx.Response(429, json=body, headers={"Retry-After": "1"})  # noqa: E731
    with make_client(handler) as client:
        with pytest.raises(RateLimitError) as excinfo:
            client.check(b"RIFFfake", language="de")
    assert excinfo.value.retry_after == 1.0
    assert excinfo.value.message.startswith("Rate limit exceeded")


def test_unassessable_clip():
    with make_client(lambda r: httpx.Response(
        200, json={**OK_BODY, "assessable": False, "reason": "no_speech"}
    )) as client:
        r = client.check(b"RIFFfake", language="de")
    assert r.assessable is False and r.reason == "no_speech"


def test_language_is_required():
    with make_client(lambda r: httpx.Response(200, json=OK_BODY)) as client:
        with pytest.raises(TypeError):
            client.check(b"RIFFfake")  # type: ignore[call-arg]


def test_transcript():
    heard = "She studied at the university."
    with make_client(lambda r: httpx.Response(200, json={**OK_BODY, "transcript": heard})) as c:
        assert c.check(b"RIFFfake", sentence="No", language="en").transcript == heard
    with make_client(lambda r: httpx.Response(200, json=OK_BODY)) as c:  # an older API
        assert c.check(b"RIFFfake", sentence="No", language="en").transcript is None
