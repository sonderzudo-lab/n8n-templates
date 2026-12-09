# test results

ran on 2026-12-09 in a throwaway n8n container thats already deleted. this is the boring log of what i actually tested and what i didnt

## setup

- Container `n8n-templates-scratch` from the local image `n8nio/n8n:latest` (n8n **2.12.2**), new volume `n8n-templates-scratch-data`, published only on `127.0.0.1:5679`. No other image was pulled; no other container or volume was touched.
- A throwaway owner account with fake values was created in that container for the editor UI and its REST API; it was deleted with the container.
- Mock services (`_testing/mock-server.js`) ran **inside** the container on 127.0.0.1: a fake OpenAI-compatible chat API (`/v1/chat/completions`), a fake Telegram Bot API, fake product pages, fake RSS feeds, a Google Sheets stand-in endpoint and an SMTP sink. The mock Telegram API rejects messages whose HTML would fail Telegram's own entity parser.
- Test credentials (fake values only) pointed the real n8n nodes at those mocks: an *OpenAI* credential with Base URL `http://127.0.0.1:8787/v1` and a fake key, a *Telegram* credential with Base URL `http://127.0.0.1:8787` and a fake token, an *SMTP* credential to `127.0.0.1:2525`. No real account, credential or paid API was used.
- Test copies of the workflows (`_testing/test-copies/`) differ from the templates only as listed under each template below.

## how they were run

- `n8n import:workflow` (inside the container) for all templates and test copies.
- `n8n execute --id` was tried first and **does not work for these workflows on n8n 2.12.2**: it needs a Manual Trigger, the Data Table node fails with "Attempted to use Data table node but the module is disabled", and the LangChain nodes fail with "Cannot query license state because license provider has not been set". Both are limits of the CLI process, not of the workflows.
- So every test copy was **published** (`n8n publish:workflow`, then container restart) and started through a production webhook in the running server. The schedule-based test copies got an extra `TEST webhook start` node (Webhook, path `test-...`) connected to the same first node as the Schedule Trigger. Per-node results were read from `GET /rest/executions/<id>`; outgoing messages from the mock log.
- The final `workflow.json` files are `n8n export:workflow` output with ids, version data and credentials removed. They were compared node by node with the generated templates (identical) and imported again through the editor's `POST /rest/workflows` (the same call the UI import uses): 3 of 3 created without errors. `n8n import:workflow` refuses them only because the CLI requires an `id`, which a shareable template must not have.
- The full log of the final run is in `_testing/final-test-run.log` (executions 45 to 55).

## 1. lead intake with ai qualification

Test copy changes: webhook path `lead-intake-test`; the **Google Sheets node was replaced by an HTTP Request to the mock** (same node name and position) because Google's API cannot be redirected to a local mock.

| Case (POST to the production webhook) | HTTP answer | Result |
|---|---|---|
| Hot: "budget approved", company `Acme & Filhos <Ltda>` | 200 | score 88, `hot`, row saved, Telegram alert sent with `&` and `<>` HTML-escaped |
| Warm: asks for a quote | 200 | score 55, `warm`, row saved, no alert |
| Cold: "just looking around" | 200 | score 25, `cold`, row saved, no alert |
| Invalid: empty name, bad email, 3-digit phone | 422 | `["name is required","email is not valid","phone looks too short"]`, AI not called |
| AI failure (mock LLM answers HTTP 500) | 200 | retried by the node, then the chain's error output: `needs_review`, `ai_error` filled, row saved, review alert sent |
| Honeypot field `website_url` filled | 422 | `["spam"]` |
| Form-encoded body with Portuguese field names (`nome`, `telefone`, `empresa`, `mensagem` with accents) | 200 | fields mapped, accents kept, score 88, `hot`, alert sent |

Also checked in the LLM request: only the email domain is sent, never the full address; the Structured Output Parser's JSON instructions are appended and its `{ "output": {...} }` answer is parsed.

Exercised for real (against mocks): Webhook, Set, Code (x2), IF, Respond to Webhook (x2), Basic LLM Chain, OpenAI Chat Model, Structured Output Parser, Switch, Telegram (x2), No Operation.
**Not exercised: the Google Sheets node** (stand-in used). Needs a real Google credential and a sheet with the header row from the README. Its configuration is *append* with *Map automatically*, so it depends on that header row.

## 2. website and price change monitor

Test copy change: the list in *Pages to watch* points to 3 mock pages (one returns HTTP 503) plus the template's **two real books.toscrape.com pages** (public scraping sandbox; plain GET requests).

| Run | Situation | Result |
|---|---|---|
| 1 (execution 4) | empty Data Table | table created, 3 values stored as `first_seen`, no change alert; 503 page sent "Could not check" |
| 2 | nothing changed | `unchanged`, only the 503 alert |
| 3 | mock product 1: R$ 199,90 -> R$ 179,90; product 2 price element removed | "Change detected" with old and new price; "Could not check ... selector matched nothing" for product 2; product 2's last good value kept in the table |
| final A (execution 52) | prices equal to the stored ones | only the 503 alert |
| final B (execution 53) | same changes as run 3 | same three alerts as run 3 |

Real pages: `p.price_color` returned `£51.77` and `p.instock.availability` returned `In stock (20 available)`.
Exercised for real: Schedule Trigger (activated, but runs were started by the test webhook), Data Table (create if not exists, get all, upsert), Code (x2), HTTP Request (success and error output), HTML, Set (x3), Filter, Switch, Telegram (x2, against the mock).
Not exercised: the 6-hour schedule firing by itself; a real Telegram bot.

## 3. daily rss digest with ai summary

Two test copies: one with **mock feeds** (an old item, the same story in two feeds with and without `utm_source`, and a feed URL that returns 404) and one with the **template's real feeds** (Hacker News, BBC Technology, The Verge). Both use the mock LLM, Telegram and SMTP.

| Run | Items per step | Result |
|---|---|---|
| Mock feeds (execution 54) | 7 read (404 feed skipped) -> 6 valid -> 5 in last 24 h -> 4 after de-duplication -> 1 bundle | digest sent to Telegram (mock) and by email (SMTP sink: subject `Daily tech digest - 09/12/2026`, plain text, UTF-8) |
| Real feeds (execution 55) | 51 read -> 51 valid -> 40 in last 24 h -> 40 unique -> top 25 | prompt with 25 real articles built correctly (BBC `at_medium`/`at_campaign` parameters stripped), digest sent to both mocks |

Exercised for real: Set, Split Out, RSS Read (including a failing feed), Code, Filter, Remove Duplicates, Sort, Limit, Aggregate, Basic LLM Chain, OpenAI Chat Model (mock endpoint), Telegram (mock), Send Email (real SMTP conversation with the sink).
Not exercised: the daily schedule firing by itself; a real Telegram bot and SMTP server.

## what wasnt tested (needs real creds)

- **Real LLM output quality.** Every LLM call went to the mock, which returns canned answers. The prompts, the parser wiring, the retry and the error branch were tested; the actual scores and the actual digest text of OpenAI or Ollama were not. Worth one real run with `gpt-4o-mini` or a local model before publishing (small local models sometimes break the structured JSON; then the lead lands in `needs_review`, which is the intended fallback).
- **Google Sheets append** (no Google credential).
- **Real Telegram delivery.** The messages were checked against the real node's request format and a mock that mimics Telegram's HTML entity check, but no real bot sent them.
- **Real SMTP provider** (only the local SMTP sink).
- **Ollama "By ID" model mode** was not run; the node reads `model.value` the same way in both modes.

## stuff that broke and got fixed

- `URL` is not available in the Code node's task runner sandbox, so link normalization silently dropped every article. Rewritten with plain string handling.
- On `lmChatOpenAi` 1.3 the `model` parameter is a resource locator (`{ "__rl": true, "mode": "list", "value": ... }`), not a plain string; a plain string fails with "Could not get parameter".
- The Telegram node always sets a parse mode (Markdown when none is chosen), so a single `_` in a URL or name would make Telegram reject the message. All Telegram messages now use HTML mode with every value escaped.
- JavaScript template literals inside an n8n expression added a stray space after each `\n`; the digest prompt now uses string concatenation.
- The mock LLM first scored every lead as hot because it read the whole system prompt; fixed in the mock (test harness only, not in the templates).

## cleanup

`docker rm -f n8n-templates-scratch` and `docker volume rm n8n-templates-scratch-data` both succeeded; no other container or volume was touched.
