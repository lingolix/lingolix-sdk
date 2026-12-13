# lingolix

Python client for the [Lingolix](https://lingolix.com) pronunciation scoring API. Send a
recording, get back per-syllable accuracy with expected vs. detected IPA and
timing — in 22 languages.

Get an API key at [lingolix.com/api-portal](https://lingolix.com/api-portal), then set
`LINGOLIX_API_KEY` in your environment. Keep it server-side — never ship it to a browser.

## Install

```bash
pip install lingolix      # or: uv add lingolix
```

## Usage

```python
from lingolix import Lingolix

with Lingolix() as client:                       # key from $LINGOLIX_API_KEY
    r = client.check("audio.wav", sentence="Guten Morgen", language="de")

    print(r.overall, r.accuracy, r.fluency, r.speaking_rate)
    for word in r.words:
        for s in word.syllables:
            print(s.text, s.expected_ipa, "→", s.detected_ipa, round(s.accuracy, 2))
```

Async is the same class with an `Async` prefix:

```python
from lingolix import AsyncLingolix

async with AsyncLingolix() as client:
    r = await client.check(audio_bytes, sentence="こんにちは", language="ja")
```

`check()` takes a path, `bytes`, or any file-like object. Drop `sentence` and the audio is
transcribed first, then scored against its own transcription — useful for free-form speech.

## Result shape

| Field | Meaning |
| --- | --- |
| `text` | What the audio was scored against — your `sentence`, or the transcription |
| `overall` | The score to show, 0–1: `accuracy` and `fluency` weighted as human raters weigh them |
| `accuracy` | How well the sounds were pronounced, 0–1 |
| `fluency` | Pace and pauses, 0–1; `None`/`null` when the utterance is too short to time (then `overall` = `accuracy`) |
| `completeness` | How much of the expected utterance was actually said, 0–1 |
| `speaking_rate` | Syllables (Japanese: morae) per second |
| `target_speaking_rate` | Pace from which `fluency` gets full credit (60% of a typical native pace) |
| `model_version` | Which model and scoring produced the numbers, e.g. `"2026-11"`; changes when an update shifts scores |
| `assessable`, `reason` | `assessable` is false when the recording can't be graded (silence or noise): ask for a new recording instead of showing errors. `reason` says why: `"no_speech"` or `"noisy"`. A different sentence is scored as said |
| `transcript` | What was heard, whatever the sentence, to spot a recording of the wrong sentence; `""` when nothing was said. Which words, not how well: grade with the scores, never by comparing it with `text` |
| `words[]` | `text`, `accuracy`, `completeness`, `start_ms`, `end_ms`, `char_start`, `char_end`, `hesitation_ms` (pause before or inside the word, else `None`/`null`), `is_error` (mark the word wrong; same as `accuracy < 0.7`), `reading` (Japanese romaji) |
| `words[].syllables[]` | `text`, `expected_ipa`, `detected_ipa`, `accuracy`, `completeness`, `duration_ms`, `start_ms`, `end_ms`, `is_missing`, `is_extra`, `reading` (Chinese pinyin, Japanese romaji), `prosody` |

`prosody` is the tone (Chinese) or pitch accent (Japanese), else `None`/`null`: `kind`
(`"tone"` or `"pitch"`), `expected` and `heard` (zh: `"1"`–`"5"`, `"2|3"` under third-tone
sandhi; ja: `"H"` / `"L"`), `score` and `is_error`. In Chinese, each character is one word,
and a wrong tone marks it wrong.

## Errors

Every failure is a subclass of `LingolixError` carrying `.status` and `.detail`.

| Class | HTTP | Cause |
| --- | --- | --- |
| `InvalidAudioError` | 400, 413 | Undecodable audio, or over the 10 MiB limit |
| `AuthenticationError` | 401 | Missing, malformed or unknown API key |
| `SubscriptionError` | 403 | No active API subscription |
| `QuotaExceededError` | 402 | Monthly quota used up, and overage is off or at its spend cap; don't retry |
| `RateLimitError` | 429 | Too many requests; retry after `retry_after` seconds |
| `ServiceUnavailableError` | 503 | Scoring service temporarily down |

`QuotaExceededError` also carries `plan`, `remaining_minutes`, `quota_percentage` and
`upgrade_url`:

```python
from lingolix import Lingolix, QuotaExceededError

try:
    r = Lingolix().check("audio.wav", language="en")
except QuotaExceededError as e:
    print(f"{e.plan} plan is out of minutes — upgrade at {e.upgrade_url}")
```

## Languages

`bg cs da de el en es fi fr hu it ja ko nb nl pl pt ru sv tr uk zh` — `language` is required.

## Audio

Anything ffmpeg can read: WAV, MP3, M4A, OGG/Opus, FLAC, WebM. Uploads are capped at
10 MiB, checked client-side before sending. Prefer a compressed format — a single utterance
is well under 1 MiB as MP3 or Opus.

## Links

- [TypeScript client](https://www.npmjs.com/package/@lingolix/sdk)
- [API documentation](https://lingolix.com/api-portal/docs)
- [Pricing](https://lingolix.com/api-portal/pricing)
- [Source and issues](https://github.com/lingolix/lingolix-sdk)

MIT licensed.
