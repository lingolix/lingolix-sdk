# Lingolix SDK

Official clients for the [Lingolix](https://lingolix.com) pronunciation scoring API. Send a
recording, get back per-syllable accuracy with expected vs. detected IPA and
timing — in 22 languages.

[![PyPI](https://img.shields.io/pypi/v/lingolix)](https://pypi.org/project/lingolix/)
[![npm](https://img.shields.io/npm/v/@lingolix/sdk)](https://www.npmjs.com/package/@lingolix/sdk)

| Client | Install | Docs |
| --- | --- | --- |
| Python (sync + async) | `pip install lingolix` | [python/README.md](python/README.md) |
| TypeScript / JavaScript | `npm install @lingolix/sdk` | [typescript/README.md](typescript/README.md) |

Get an API key at [lingolix.com/api-portal](https://lingolix.com/api-portal), then set
`LINGOLIX_API_KEY` in your environment. Keep it server-side — never ship it to a browser.

```python
from lingolix import Lingolix

with Lingolix() as client:
    r = client.check("audio.wav", sentence="Guten Morgen", language="de")
    print(r.overall, [s.text for w in r.words for s in w.syllables])
```

```ts
import { Lingolix } from "@lingolix/sdk";

const r = await new Lingolix().check({ audio, sentence: "Guten Morgen", language: "de" });
console.log(r.overall, r.words.flatMap((w) => w.syllables.map((s) => s.text)));
```

Both wrap a single endpoint — `POST /api/pronunciation/v4/check` — with typed results and
typed errors. That is deliberately the whole surface.

## Upgrading from 0.4

0.5 calls API v4 (0.4 calls v3, which is switched off on 1 March 2027):

- An exhausted quota raises `QuotaExceededError` from HTTP 402; HTTP 429 now raises the new
  `RateLimitError`, with the seconds to wait in `retry_after` (TS: `retryAfter`).
- Syllables have no `pitch` any more (and the `Pitch` type is gone): use `prosody` for
  Chinese tones and Japanese pitch accent.
- `language` is required (0.4 defaulted to `"ja"`, so a forgotten language was scored as
  Japanese).
- Results have `assessable` and `reason`: when `assessable` is false, ask for a new
  recording instead of showing errors.
- Results have `transcript`, what was heard: a different sentence than the one you sent
  shows there (it is scored as said, so it scores low).
- Error messages and `QuotaExceededError`'s `plan`, `upgrade_url` etc. are filled in again
  (0.4 read the wrong field of the error body).

## Development

```bash
cd python     && uv sync && uv run pytest && uv run mypy src && uv run ruff check .
cd typescript && npm install && npm run typecheck && npm test
```

Tests mock the transport, so no API key or network is needed.

## Releasing

Tag `py-v<version>` to publish the Python package, `ts-v<version>` for the npm package.
The two version independently, and a tag that disagrees with `__version__` or
`package.json` fails the build rather than publishing a number you can never reuse.

PyPI publishes via trusted publishing (OIDC) — no token in repository secrets. The npm
job still needs an `NPM_TOKEN` secret, because npm can't pre-configure trusted publishing
for a package name that doesn't exist yet; switch it over once `@lingolix/sdk` is on the
registry.

## Links

- [API documentation](https://lingolix.com/api-portal/docs)
- [Pricing](https://lingolix.com/api-portal/pricing)
- [Issues](https://github.com/lingolix/lingolix-sdk/issues)

MIT licensed.
