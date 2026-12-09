"""Builds the three n8n template workflows (real versions) and their test copies.

Usage: python build.py <out_dir>
Writes <out_dir>/<slug>.template.json and <out_dir>/<slug>.test.json (+ extra test variants).
"""
import copy
import json
import sys
import uuid
from pathlib import Path

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

NS = uuid.UUID("6f1c2b44-1d0e-4c55-9a43-2f6d1f7e0a10")


def nid(wf, name):
    return str(uuid.uuid5(NS, wf + "/" + name))


class WF:
    def __init__(self, slug, name):
        self.slug, self.name = slug, name
        self.nodes, self.conn = [], {}

    def node(self, name, type_, version, pos, params, **extra):
        n = {"parameters": params, "id": nid(self.slug, name), "name": name, "type": type_,
             "typeVersion": version, "position": list(pos)}
        n.update(extra)
        self.nodes.append(n)
        return name

    def sticky(self, key, content, pos, w, h, color=None):
        p = {"content": content, "height": h, "width": w}
        if color:
            p["color"] = color
        self.nodes.append({"parameters": p, "id": nid(self.slug, "sticky-" + key), "name": "Sticky Note " + key,
                           "type": "n8n-nodes-base.stickyNote", "typeVersion": 1, "position": list(pos)})

    def link(self, src, dst, out=0, kind="main", inp=0):
        c = self.conn.setdefault(src, {}).setdefault(kind, [])
        while len(c) <= out:
            c.append([])
        c[out].append({"node": dst, "type": kind, "index": inp})

    def dump(self):
        return {"name": self.name, "nodes": self.nodes, "connections": self.conn, "pinData": {},
                "settings": {"executionOrder": "v1"}, "meta": {}}


def cond(left, op_type, op, right="", single=False, cid="c"):
    o = {"type": op_type, "operation": op}
    if single:
        o["singleValue"] = True
    return {"id": cid, "leftValue": left, "rightValue": right, "operator": o}


def conditions(*conds, loose=False):
    return {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose" if loose else "strict",
                        "version": 2},
            "conditions": list(conds), "combinator": "and"}


def assign(name, value, type_="string"):
    return {"id": str(uuid.uuid5(NS, "a/" + name)), "name": name, "value": value, "type": type_}


def rm_col(id_):
    return {"id": id_, "displayName": id_, "required": False, "defaultMatch": False, "display": True,
            "type": "string", "canBeUsedToMatch": True, "readOnly": False, "removed": False}


def tg_html(*lines):
    """Telegram text as one expression. The Telegram node always sets a parse mode, so values are
    HTML-escaped and the message is sent with parse_mode HTML (a stray _ or * would break Markdown)."""
    body = ",\n    ".join(lines)
    return ("={{ (() => {\n"
            "  const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');\n"
            "  return [\n    " + body + ",\n  ].filter((line) => line !== null).join('\\n');\n"
            "})() }}")


TG_FIELDS = {"appendAttribution": False, "disable_web_page_preview": True, "parse_mode": "HTML"}

OPENAI = "@n8n/n8n-nodes-langchain.lmChatOpenAi"
CHAIN = "@n8n/n8n-nodes-langchain.chainLlm"
PARSER = "@n8n/n8n-nodes-langchain.outputParserStructured"


# ---------------------------------------------------------------------------
# 1. Lead intake with AI qualification
# ---------------------------------------------------------------------------
def lead_intake():
    w = WF("lead", "Lead intake with AI qualification (webhook, LLM score, Google Sheets, Telegram)")
    S = "Settings (edit me)"
    V = "Validate & normalize lead"

    w.sticky("main", """## Lead intake with AI qualification

Receives leads from any website form, checks the data, lets an LLM score each lead from 0 to 100, saves every lead to Google Sheets and pings you on Telegram when a hot lead arrives.

### How it works
1. **Webhook** receives a `POST` (JSON or form-encoded) with `name`, `email`, `phone`, `company`, `message`, `source`.
2. **Validate & normalize** trims fields, lowercases the email, cleans the phone and rejects bad requests with HTTP 422.
3. The form gets an instant `200 OK`, then the **AI step** scores the lead against your business description.
4. The lead is appended to **Google Sheets** and routed: hot leads and failed AI runs alert you on **Telegram**.

### Setup (about 10 minutes)
1. Open **Settings (edit me)**: describe your business and ideal customer, set the thresholds and your Telegram chat ID.
2. **OpenAI Chat Model**: add an OpenAI credential. For Ollama, LM Studio, OpenRouter or Groq set the credential's *Base URL* (Ollama: `http://localhost:11434/v1`, any API key), then pick the model from the list or set it *By ID* (e.g. `llama3.1:8b`).
3. **Append lead to Google Sheet**: connect Google, pick the spreadsheet and tab. Add a header row with: `received_at, name, email, phone, company, source, message, score, category, intent, summary, next_step, ai_error`.
4. **Telegram** nodes: add a bot token from @BotFather.
5. Publish the workflow and point your form to the **production** webhook URL.

Test with:
```
curl -X POST <webhook-url> -H 'Content-Type: application/json' \\
 -d '{"name":"Ana","email":"ana@example.com","message":"We have budget for an automation project this month"}'
```""", (-1180, -460), 620, 980)

    w.sticky("intake", "### 1. Receive and validate\nBad requests get HTTP 422 with the list of errors. Valid ones get 200 right away, so the form never waits for the AI.",
             (-500, -200), 1100, 460, 7)
    w.sticky("ai", "### 2. AI qualification\nOnly the email *domain* is sent to the model, not the full address. If the model fails or returns bad JSON, the red error output marks the lead `needs_review` instead of losing it.",
             (640, -200), 760, 640, 6)
    w.sticky("out", "### 3. Save and notify\nEvery lead goes to the sheet. Telegram alerts only for **hot** leads and for leads the AI could not score. Warm and cold leads are only logged.",
             (1440, -200), 820, 760, 4)

    w.node("Lead form (POST)", "n8n-nodes-base.webhook", 2.1, (-460, 40),
           {"httpMethod": "POST", "path": "lead-intake", "responseMode": "responseNode", "options": {}},
           webhookId=nid("lead", "webhook-id"))
    w.node(S, "n8n-nodes-base.set", 3.4, (-240, 40), {
        "assignments": {"assignments": [
            assign("business_description", "We build automations and AI assistants for small and medium businesses (n8n, WhatsApp, CRMs)."),
            assign("ideal_customer", "Companies with 5 to 200 employees, a clear process to automate and budget for a project in the next 3 months."),
            assign("hot_threshold", 70, "number"),
            assign("warm_threshold", 40, "number"),
            assign("telegram_chat_id", "YOUR_TELEGRAM_CHAT_ID"),
        ]},
        "includeOtherFields": True, "options": {}})
    w.node(V, "n8n-nodes-base.code", 2, (-20, 40), {"jsCode": r"""// Accepts JSON or form-encoded bodies and common Portuguese field names.
// change REQUIRED to decide which fields are mandatory
const REQUIRED = ['name', 'email'];

return $input.all().map((item) => {
  const b = item.json.body ?? {};
  const pick = (...keys) => {
    for (const k of keys) {
      const v = b[k];
      if (v !== undefined && v !== null && String(v).trim() !== '') return String(v).trim();
    }
    return '';
  };

  const lead = {
    name: pick('name', 'full_name', 'nome').replace(/\s+/g, ' '),
    email: pick('email', 'e-mail').toLowerCase(),
    phone: pick('phone', 'telefone', 'whatsapp').replace(/[^\d+]/g, ''),
    company: pick('company', 'empresa'),
    message: pick('message', 'mensagem', 'notes').slice(0, 2000),
    source: pick('source', 'utm_source', 'origem') || 'website',
  };

  const errors = [];
  for (const f of REQUIRED) if (!lead[f]) errors.push(`${f} is required`);
  if (lead.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(lead.email)) errors.push('email is not valid');
  if (lead.phone && lead.phone.replace(/\D/g, '').length < 8) errors.push('phone looks too short');
  // hidden honeypot field: real people leave it empty, bots fill it
  if (pick('website_url')) errors.push('spam');

  return { json: { ...lead, received_at: new Date().toISOString(), valid: errors.length === 0, errors } };
});
"""})
    w.node("Is the lead valid?", "n8n-nodes-base.if", 2.3, (200, 40), {
        "conditions": conditions(cond("={{ $json.valid }}", "boolean", "true", single=True)), "options": {}})
    w.node("Reply 422 (invalid data)", "n8n-nodes-base.respondToWebhook", 1.5, (420, 160), {
        "respondWith": "json",
        "responseBody": "={{ { ok: false, errors: $json.errors } }}",
        "options": {"responseCode": 422}})
    w.node("Reply 200 (received)", "n8n-nodes-base.respondToWebhook", 1.5, (420, -60), {
        "respondWith": "json",
        "responseBody": "={{ { ok: true, message: 'Thanks! We received your request.' } }}",
        "options": {}})

    w.node("AI: score & classify lead", CHAIN, 1.9, (720, -60), {
        "promptType": "define",
        "text": """=New lead from the website form:
Name: {{ $json.name }}
Company: {{ $json.company || 'not given' }}
Email domain: {{ $json.email.split('@')[1] }}
Phone given: {{ $json.phone ? 'yes' : 'no' }}
Source: {{ $json.source }}
Message:
\"\"\"
{{ $json.message || '(empty)' }}
\"\"\"""",
        "hasOutputParser": True,
        "messages": {"messageValues": [{"message": """=You qualify inbound sales leads for this business:
{{ $('Settings (edit me)').first().json.business_description }}

Ideal customer: {{ $('Settings (edit me)').first().json.ideal_customer }}

Give a score from 0 to 100 (100 = perfect fit and ready to buy). Consider fit with the ideal customer, buying intent, urgency, budget signals and how specific the request is. Free email domains (gmail, hotmail...) and vague messages lower the score; company domains and concrete projects raise it.
Write "intent", "summary" and "next_step" in the same language as the lead's message. Be brief and factual; never invent details that are not in the lead."""}]},
        "batching": {}},
        onError="continueErrorOutput", retryOnFail=True, maxTries=2, waitBetweenTries=3000)
    w.node("OpenAI Chat Model", OPENAI, 1.3, (640, 200), {
        "model": {"__rl": True, "mode": "list", "value": "gpt-4o-mini", "cachedResultName": "gpt-4o-mini"}, "responsesApiEnabled": False, "options": {"temperature": 0.2}})
    w.node("Lead score schema", PARSER, 1.3, (860, 200), {
        "schemaType": "manual",
        "inputSchema": json.dumps({
            "type": "object",
            "properties": {
                "score": {"type": "integer", "minimum": 0, "maximum": 100, "description": "0 = not a fit, 100 = ready to buy"},
                "intent": {"type": "string", "description": "What the lead wants, in a few words"},
                "summary": {"type": "string", "description": "One or two sentences for the sales team"},
                "next_step": {"type": "string", "description": "Recommended next action"},
            },
            "required": ["score", "intent", "summary", "next_step"],
        }, indent=2)})
    w.node("Build lead record", "n8n-nodes-base.code", 2, (1120, 40), {"mode": "runOnceForEachItem", "jsCode": r"""// Runs once per lead, on both the success and the error path of the AI step.
const s = $('Settings (edit me)').first().json;
const lead = $('Validate & normalize lead').item.json;
const ai = $json.output ?? null;

const raw = ai ? Number(ai.score) : NaN;
const score = Number.isFinite(raw) ? Math.max(0, Math.min(100, Math.round(raw))) : null;

let category = 'needs_review';
if (score !== null) category = score >= s.hot_threshold ? 'hot' : score >= s.warm_threshold ? 'warm' : 'cold';

const err = $json.error;
return {
  json: {
    received_at: lead.received_at,
    name: lead.name,
    email: lead.email,
    phone: lead.phone,
    company: lead.company,
    source: lead.source,
    message: lead.message,
    score,
    category,
    intent: ai?.intent ?? '',
    summary: ai?.summary ?? '',
    next_step: ai?.next_step ?? 'Review manually: the AI could not score this lead',
    ai_error: score === null ? String(err?.message ?? err ?? 'AI returned no score') : '',
  },
};
"""})
    w.node("Append lead to Google Sheet", "n8n-nodes-base.googleSheets", 4.7, (1500, -60), {
        "operation": "append",
        "documentId": {"__rl": True, "value": "", "mode": "list", "cachedResultName": ""},
        "sheetName": {"__rl": True, "value": "", "mode": "list", "cachedResultName": ""},
        "columns": {"mappingMode": "autoMapInputData", "value": {}, "matchingColumns": [], "schema": [],
                    "attemptToConvertTypes": False, "convertFieldsToString": False},
        "options": {}})
    w.node("Route by category", "n8n-nodes-base.switch", 3.4, (1500, 200), {
        "rules": {"values": [
            {"conditions": conditions(cond("={{ $json.category }}", "string", "equals", "hot", cid="hot")),
             "renameOutput": True, "outputKey": "Hot"},
            {"conditions": conditions(cond("={{ $json.category }}", "string", "equals", "needs_review", cid="rev")),
             "renameOutput": True, "outputKey": "Needs review"},
        ]},
        "options": {"fallbackOutput": "extra", "renameFallbackOutput": "Warm or cold"}})
    tg_common = {"chatId": "={{ $('Settings (edit me)').first().json.telegram_chat_id }}",
                 "additionalFields": dict(TG_FIELDS)}
    w.node("Telegram: hot lead alert", "n8n-nodes-base.telegram", 1.2, (1780, 80), {
        **tg_common,
        "text": tg_html("'<b>Hot lead: ' + $json.score + '/100</b>'",
                        "esc($json.name) + ($json.company ? ' - ' + esc($json.company) : '')",
                        "'Email: ' + esc($json.email)",
                        "$json.phone ? 'Phone: ' + esc($json.phone) : null",
                        "'Intent: ' + esc($json.intent)",
                        "''",
                        "esc($json.summary)",
                        "''",
                        "'<b>Next step:</b> ' + esc($json.next_step)")},
           webhookId=nid("lead", "tg-hot"))
    w.node("Telegram: needs manual review", "n8n-nodes-base.telegram", 1.2, (1780, 280), {
        **tg_common,
        "text": tg_html("'<b>Lead needs manual review</b> (the AI could not score it)'",
                        "esc($json.name) + ' - ' + esc($json.email)",
                        "'Message: ' + esc($json.message.slice(0, 500))",
                        "'Error: ' + esc($json.ai_error)")},
           webhookId=nid("lead", "tg-review"))
    w.node("Warm or cold: sheet only", "n8n-nodes-base.noOp", 1, (1780, 460), {})

    w.link("Lead form (POST)", S)
    w.link(S, V)
    w.link(V, "Is the lead valid?")
    w.link("Is the lead valid?", "Reply 200 (received)", 0)
    w.link("Is the lead valid?", "Reply 422 (invalid data)", 1)
    w.link("Reply 200 (received)", "AI: score & classify lead")
    w.link("OpenAI Chat Model", "AI: score & classify lead", kind="ai_languageModel")
    w.link("Lead score schema", "AI: score & classify lead", kind="ai_outputParser")
    w.link("AI: score & classify lead", "Build lead record", 0)
    w.link("AI: score & classify lead", "Build lead record", 1)
    w.link("Build lead record", "Append lead to Google Sheet")
    w.link("Build lead record", "Route by category")
    w.link("Route by category", "Telegram: hot lead alert", 0)
    w.link("Route by category", "Telegram: needs manual review", 1)
    w.link("Route by category", "Warm or cold: sheet only", 2)
    return w


# ---------------------------------------------------------------------------
# 2. Website / price change monitor
# ---------------------------------------------------------------------------
PAGES_TEMPLATE = r"""// One entry per value to watch.
// selector = CSS selector of the element that holds the value (price, stock, title...)
// tip: in Chrome, right-click the value > Inspect > right-click the element > Copy > Copy selector
return [
  {
    name: 'A Light in the Attic - price',
    url: 'https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html',
    selector: 'p.price_color',
  },
  {
    name: 'Tipping the Velvet - stock',
    url: 'https://books.toscrape.com/catalogue/tipping-the-velvet_999/index.html',
    selector: 'p.instock.availability',
  },
].map((page) => ({ json: page }));
"""

PAGES_TEST = r"""// TEST COPY: local mock pages + one real public scraping sandbox page.
return [
  { name: 'Mock product 1 - price', url: 'http://127.0.0.1:8787/shop/product-1', selector: 'p.price' },
  { name: 'Mock product 2 - price', url: 'http://127.0.0.1:8787/shop/product-2', selector: 'p.price' },
  { name: 'Mock broken page', url: 'http://127.0.0.1:8787/shop/broken', selector: 'p.price' },
  { name: 'A Light in the Attic - price', url: 'https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html', selector: 'p.price_color' },
  { name: 'Tipping the Velvet - stock', url: 'https://books.toscrape.com/catalogue/tipping-the-velvet_999/index.html', selector: 'p.instock.availability' },
].map((page) => ({ json: page }));
"""


def monitor():
    w = WF("monitor", "Website and price change monitor (HTML extract, Data Table, Telegram alerts)")
    P = "Pages to watch (edit me)"
    TABLE = {"__rl": True, "value": "page_monitor_values", "mode": "name"}

    w.sticky("main", """## Website and price change monitor

Checks a list of web pages on a schedule, reads one value from each page (a price, a stock label, a headline) and sends a Telegram alert **only when the value changes**, showing the old and the new value. Values are stored in an n8n **Data Table**, so nothing external is needed.

### How it works
1. **Schedule** runs every 6 hours.
2. **Pages to watch** lists the URL and CSS selector of each value.
3. **Fetch page** + **Extract current value** read the value from the HTML.
4. **Compare** looks up the value saved on the last run: `changed`, `unchanged`, `first_seen` or `not_found`.
5. Changes go to Telegram; pages that fail to load or whose selector no longer matches send a "check failed" alert.

### Setup (about 5 minutes)
1. Edit **Pages to watch (edit me)**: name, URL and CSS selector per value. The examples use books.toscrape.com, a site made for scraping practice.
2. Add a Telegram bot credential (from @BotFather) to both Telegram nodes and replace `YOUR_TELEGRAM_CHAT_ID`.
3. Run once by hand: the first run only stores values (`first_seen`), no alerts.
4. Publish the workflow.

The Data Table `page_monitor_values` is created automatically on the first run.

### Customize
- Change the interval in **Every 6 hours**.
- Swap Telegram for Email, Slack or WhatsApp.
- Only respect sites whose terms allow automated checks, and keep the interval reasonable.""", (-1100, -460), 600, 1000)

    w.sticky("fetch", "### 1. Read the pages\nA page that fails to load (timeout, 4xx, 5xx) leaves through the red error output, so one bad URL does not stop the others.",
             (-440, -200), 1120, 520, 7)
    w.sticky("cmp", "### 2. Compare with the last run\nStored values live in the Data Table `page_monitor_values` (one row per URL + selector). Empty values are never saved, so a broken selector does not overwrite a good value.",
             (720, -200), 720, 520, 6)
    w.sticky("alert", "### 3. Alert\nOnly `changed` and `not_found` produce a message. `first_seen` and `unchanged` are silent.",
             (1480, -200), 600, 720, 4)

    w.node("Every 6 hours", "n8n-nodes-base.scheduleTrigger", 1.3, (-400, 40),
           {"rule": {"interval": [{"field": "hours", "hoursInterval": 6}]}})
    w.node("Ensure data table exists", "n8n-nodes-base.dataTable", 1.1, (-180, 40), {
        "resource": "table", "operation": "create", "tableName": "page_monitor_values",
        "columns": {"column": [{"name": n, "type": "string"} for n in ("key", "name", "url", "value", "checked_at")]},
        "options": {"createIfNotExists": True}})
    w.node(P, "n8n-nodes-base.code", 2, (40, 40), {"jsCode": PAGES_TEMPLATE})
    w.node("Fetch page", "n8n-nodes-base.httpRequest", 4.4, (260, 40), {
        "url": "={{ $json.url }}",
        "sendHeaders": True,
        "headerParameters": {"parameters": [
            {"name": "User-Agent", "value": "Mozilla/5.0 (compatible; n8n-page-monitor/1.0)"},
            {"name": "Accept", "value": "text/html,application/xhtml+xml"}]},
        "options": {"response": {"response": {"responseFormat": "text", "outputPropertyName": "html"}},
                    "timeout": 30000}},
        onError="continueErrorOutput", retryOnFail=True, maxTries=2, waitBetweenTries=5000)
    w.node("Extract current value", "n8n-nodes-base.html", 1.2, (480, -40), {
        "operation": "extractHtmlContent", "dataPropertyName": "html",
        "extractionValues": {"values": [{"key": "value",
                                          "cssSelector": "={{ $('Pages to watch (edit me)').item.json.selector }}"}]},
        "options": {"trimValues": True, "cleanUpText": True}})
    w.node("Tidy result", "n8n-nodes-base.set", 3.4, (760, -40), {
        "assignments": {"assignments": [
            assign("key", "={{ $('Pages to watch (edit me)').item.json.url }} | {{ $('Pages to watch (edit me)').item.json.selector }}"),
            assign("name", "={{ $('Pages to watch (edit me)').item.json.name }}"),
            assign("url", "={{ $('Pages to watch (edit me)').item.json.url }}"),
            assign("value", "={{ String($json.value ?? '').trim() }}"),
            assign("checked_at", "={{ $now.toISO() }}"),
        ]}, "options": {}})
    w.node("Read stored values", "n8n-nodes-base.dataTable", 1.1, (980, -40), {
        "operation": "get", "dataTableId": TABLE, "returnAll": True},
        executeOnce=True, alwaysOutputData=True)
    w.node("Compare with last value", "n8n-nodes-base.code", 2, (1200, -40), {"jsCode": r"""// status: changed | unchanged | first_seen | not_found
const stored = new Map();
for (const row of $('Read stored values').all()) {
  if (row.json.key) stored.set(row.json.key, row.json.value);
}

return $('Tidy result').all().map(({ json: page }) => {
  const old_value = stored.has(page.key) ? stored.get(page.key) : null;
  const new_value = page.value;
  let status = 'unchanged';
  if (!new_value) status = 'not_found';
  else if (old_value === null) status = 'first_seen';
  else if (old_value !== new_value) status = 'changed';
  return { json: { ...page, old_value, new_value, status } };
});
"""})
    w.node("Skip empty values", "n8n-nodes-base.filter", 2.3, (1520, -120), {
        "conditions": conditions(cond("={{ $json.value }}", "string", "notEmpty", single=True)), "options": {}})
    w.node("Save current value", "n8n-nodes-base.dataTable", 1.1, (1740, -120), {
        "operation": "upsert", "dataTableId": TABLE,
        "filters": {"conditions": [{"keyName": "key", "keyValue": "={{ $json.key }}"}]},
        "columns": {"mappingMode": "defineBelow",
                    "value": {k: "={{ $json.%s }}" % k for k in ("key", "name", "url", "value", "checked_at")},
                    "matchingColumns": [], "schema": [rm_col(k) for k in ("key", "name", "url", "value", "checked_at")],
                    "attemptToConvertTypes": False, "convertFieldsToString": False},
        "options": {}})
    w.node("Route by status", "n8n-nodes-base.switch", 3.4, (1520, 140), {
        "rules": {"values": [
            {"conditions": conditions(cond("={{ $json.status }}", "string", "equals", "changed", cid="ch")),
             "renameOutput": True, "outputKey": "Changed"},
            {"conditions": conditions(cond("={{ $json.status }}", "string", "equals", "not_found", cid="nf")),
             "renameOutput": True, "outputKey": "Value not found"},
        ]}, "options": {}})
    w.node("Describe missing value", "n8n-nodes-base.set", 3.4, (1740, 240), {
        "assignments": {"assignments": [
            assign("name", "={{ $json.name }}"), assign("url", "={{ $json.url }}"),
            assign("problem", "=The selector matched nothing. The page layout may have changed."),
        ]}, "options": {}})
    w.node("Describe fetch error", "n8n-nodes-base.set", 3.4, (480, 180), {
        "assignments": {"assignments": [
            assign("name", "={{ $('Pages to watch (edit me)').item.json.name }}"),
            assign("url", "={{ $('Pages to watch (edit me)').item.json.url }}"),
            assign("problem", "={{ typeof $json.error === 'string' ? $json.error : ($json.error?.message || JSON.stringify($json.error)) }}"),
        ]}, "options": {}})
    w.node("Telegram: value changed", "n8n-nodes-base.telegram", 1.2, (1760, 40), {
        "chatId": "YOUR_TELEGRAM_CHAT_ID",
        "text": tg_html("'<b>Change detected:</b> ' + esc($json.name)",
                        "'Old: ' + esc($json.old_value)",
                        "'New: ' + esc($json.new_value)",
                        "esc($json.url)"),
        "additionalFields": dict(TG_FIELDS)},
        webhookId=nid("monitor", "tg-changed"))
    w.node("Telegram: check failed", "n8n-nodes-base.telegram", 1.2, (1980, 240), {
        "chatId": "YOUR_TELEGRAM_CHAT_ID",
        "text": tg_html("'<b>Could not check:</b> ' + esc($json.name)",
                        "'Problem: ' + esc($json.problem)",
                        "esc($json.url)"),
        "additionalFields": dict(TG_FIELDS)},
        webhookId=nid("monitor", "tg-failed"))

    w.link("Every 6 hours", "Ensure data table exists")
    w.link("Ensure data table exists", P)
    w.link(P, "Fetch page")
    w.link("Fetch page", "Extract current value", 0)
    w.link("Fetch page", "Describe fetch error", 1)
    w.link("Extract current value", "Tidy result")
    w.link("Tidy result", "Read stored values")
    w.link("Read stored values", "Compare with last value")
    w.link("Compare with last value", "Skip empty values")
    w.link("Compare with last value", "Route by status")
    w.link("Skip empty values", "Save current value")
    w.link("Route by status", "Telegram: value changed", 0)
    w.link("Route by status", "Describe missing value", 1)
    w.link("Describe missing value", "Telegram: check failed")
    w.link("Describe fetch error", "Telegram: check failed")
    return w


# ---------------------------------------------------------------------------
# 3. Daily RSS digest
# ---------------------------------------------------------------------------
FEEDS_TEMPLATE = ["https://hnrss.org/frontpage", "https://feeds.bbci.co.uk/news/technology/rss.xml",
                  "https://www.theverge.com/rss/index.xml"]
FEEDS_TEST = ["http://127.0.0.1:8787/feeds/tech.xml", "http://127.0.0.1:8787/feeds/business.xml",
              "http://127.0.0.1:8787/feeds/missing.xml"]


def digest():
    w = WF("digest", "Daily RSS digest with AI summary (Telegram and email)")
    S = "Digest settings (edit me)"

    w.sticky("main", """## Daily RSS digest with AI summary

Every morning, reads your RSS feeds, keeps only the articles from the last 24 hours, removes duplicates and asks an LLM to write a short digest in the language you choose. The digest goes to Telegram and by email.

### How it works
1. **Every day at 7:00** starts the run.
2. **Digest settings** holds the feed list, language, time window and limits.
3. Each feed is read; a broken feed is skipped, not fatal.
4. Articles are cleaned (tracking parameters removed), filtered to the time window, de-duplicated by link, sorted and capped.
5. The **LLM** writes a plain-text digest with links; it is sent to Telegram and email.

If there are no new articles, nothing is sent.

### Setup (about 10 minutes)
1. Open **Digest settings (edit me)**: feeds, `language` (e.g. `English` or `Portuguese (Brazil)`), chat ID and email address.
2. **OpenAI Chat Model**: add an OpenAI credential, or point the credential's *Base URL* to Ollama (`http://localhost:11434/v1`, any API key) or another OpenAI-compatible API and set the model *By ID*.
3. **Send to Telegram**: bot token from @BotFather.
4. **Send by email**: an SMTP credential (Gmail app password, Brevo, Resend...). Delete the channel you do not need.
5. Publish the workflow.""", (-1100, -460), 600, 960)

    w.sticky("collect", "### 1. Collect\nFeed URLs live in one array in the settings node. Add or remove lines there.",
             (-440, -200), 700, 460, 7)
    w.sticky("clean", "### 2. Clean, filter and de-duplicate\nThe same story syndicated by two feeds (even with `utm_` parameters) is kept once.",
             (300, -200), 1120, 460, 6)
    w.sticky("send", "### 3. Summarize and send\nThe prompt asks for plain text under 3,500 characters, so it fits one Telegram message (limit 4,096).",
             (1460, -200), 860, 640, 4)

    w.node("Every day at 7:00", "n8n-nodes-base.scheduleTrigger", 1.3, (-400, 40),
           {"rule": {"interval": [{"triggerAtHour": 7}]}})
    w.node(S, "n8n-nodes-base.set", 3.4, (-180, 40), {
        "assignments": {"assignments": [
            assign("feeds", json.dumps(FEEDS_TEMPLATE), "array"),
            assign("language", "English"),
            assign("hours_back", 24, "number"),
            assign("max_articles", 25, "number"),
            assign("digest_title", "Daily tech digest"),
            assign("telegram_chat_id", "YOUR_TELEGRAM_CHAT_ID"),
            assign("email_to", "you@example.com"),
        ]}, "options": {}})
    w.node("One item per feed", "n8n-nodes-base.splitOut", 1, (40, 40), {
        "fieldToSplitOut": "feeds", "options": {"destinationFieldName": "feed_url"}})
    w.node("Read RSS feed", "n8n-nodes-base.rssFeedRead", 1.2, (360, 40), {
        "url": "={{ $json.feed_url }}", "options": {}}, onError="continueRegularOutput")
    w.node("Normalize articles", "n8n-nodes-base.code", 2, (580, 40), {"jsCode": r"""// Cleans every article and drops entries without a link, title or valid date
// (a feed that failed to load arrives here as an item with only an "error")
const strip = (s) => String(s ?? '').replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();

// removes tracking parameters (utm_*, at_*, ref, fbclid), the #fragment and a trailing slash,
// so the same story shared by two feeds gets the same link
const cleanLink = (u) => {
  const s = String(u ?? '').trim().replace(/#.*$/, '');
  if (!/^https?:\/\//i.test(s)) return '';
  const [base, query = ''] = s.split('?');
  const kept = query.split('&').filter((p) => p && !/^(utm_[^=]*|at_[^=]*|ref|fbclid)(=|$)/i.test(p));
  return base.replace(/\/$/, '') + (kept.length ? '?' + kept.join('&') : '');
};

const out = [];
for (const { json: a } of $input.all()) {
  const link = cleanLink(a.link);
  const title = strip(a.title);
  const date = new Date(a.isoDate || a.pubDate || '');
  if (!link || !title || isNaN(date)) continue;
  out.push({
    json: {
      title,
      link,
      source: link.split('/')[2].replace(/^www\./, ''),
      published: date.toISOString(),
      snippet: strip(a.contentSnippet || a.content || a.summary).slice(0, 300),
    },
  });
}
return out;
"""})
    w.node("Only the last N hours", "n8n-nodes-base.filter", 2.3, (800, 40), {
        "conditions": conditions(cond("={{ $json.published }}", "dateTime", "after",
                                      "={{ $now.minus({ hours: $('Digest settings (edit me)').first().json.hours_back }).toISO() }}"),
                                 loose=True), "options": {}})
    w.node("Remove duplicate articles", "n8n-nodes-base.removeDuplicates", 2, (1020, 40), {
        "operation": "removeDuplicateInputItems", "compare": "selectedFields", "fieldsToCompare": "link", "options": {}})
    w.node("Newest first", "n8n-nodes-base.sort", 1, (1240, -40), {
        "sortFieldsUi": {"sortField": [{"fieldName": "published", "order": "descending"}]}, "options": {}})
    w.node("Keep the top N", "n8n-nodes-base.limit", 1, (1240, 140), {
        "maxItems": "={{ $('Digest settings (edit me)').first().json.max_articles }}"})
    w.node("Bundle articles", "n8n-nodes-base.aggregate", 1, (1500, 40), {
        "aggregate": "aggregateAllItemData", "destinationFieldName": "articles", "options": {}})
    w.node("AI: write the digest", CHAIN, 1.9, (1720, 40), {
        "promptType": "define",
        "text": """=Write today's digest from these {{ $json.articles.length }} articles (newest first):

{{ $json.articles.map((a, i) => (i + 1) + '. ' + a.title + ' (' + a.source + ', ' + a.published + ')\\n' + a.snippet + '\\nLink: ' + a.link).join('\\n\\n') }}""",
        "messages": {"messageValues": [{"message": """=You are an editor who writes a short daily news digest.
Write the whole digest in {{ $('Digest settings (edit me)').first().json.language }}.
Rules:
- First line: {{ $('Digest settings (edit me)').first().json.digest_title }} - {{ $now.toFormat('dd/MM/yyyy') }}
- Pick the most relevant stories (at most 8). Merge stories about the same event.
- For each story: a short headline line, one or two sentences of summary, then the link on its own line.
- End with one line that says what matters most today.
- Plain text only: no Markdown, no HTML, no tables. Stay under 3500 characters.
- Use only the information given. Never invent facts, numbers or quotes."""}]},
        "batching": {}},
        retryOnFail=True, maxTries=3, waitBetweenTries=5000)
    w.node("OpenAI Chat Model", OPENAI, 1.3, (1720, 260), {
        "model": {"__rl": True, "mode": "list", "value": "gpt-4o-mini", "cachedResultName": "gpt-4o-mini"}, "responsesApiEnabled": False, "options": {"temperature": 0.3}})
    w.node("Send to Telegram", "n8n-nodes-base.telegram", 1.2, (2060, -60), {
        "chatId": "={{ $('Digest settings (edit me)').first().json.telegram_chat_id }}",
        "text": "={{ $json.text.slice(0, 3800).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;') }}",
        "additionalFields": dict(TG_FIELDS)},
        webhookId=nid("digest", "tg"))
    w.node("Send by email", "n8n-nodes-base.emailSend", 2.1, (2060, 140), {
        "fromEmail": "n8n digest <digest@example.com>",
        "toEmail": "={{ $('Digest settings (edit me)').first().json.email_to }}",
        "subject": "={{ $('Digest settings (edit me)').first().json.digest_title }} - {{ $now.toFormat('dd/MM/yyyy') }}",
        "emailFormat": "text",
        "text": "={{ $json.text }}",
        "options": {"appendAttribution": False}},
        webhookId=nid("digest", "mail"))

    w.link("Every day at 7:00", S)
    w.link(S, "One item per feed")
    w.link("One item per feed", "Read RSS feed")
    w.link("Read RSS feed", "Normalize articles")
    w.link("Normalize articles", "Only the last N hours")
    w.link("Only the last N hours", "Remove duplicate articles")
    w.link("Remove duplicate articles", "Newest first")
    w.link("Newest first", "Keep the top N")
    w.link("Keep the top N", "Bundle articles")
    w.link("Bundle articles", "AI: write the digest")
    w.link("OpenAI Chat Model", "AI: write the digest", kind="ai_languageModel")
    w.link("AI: write the digest", "Send to Telegram")
    w.link("AI: write the digest", "Send by email")
    return w


# ---------------------------------------------------------------------------
# test copies
# ---------------------------------------------------------------------------
CREDS = {
    OPENAI: {"openAiApi": {"id": "mockOpenAi000001", "name": "Mock OpenAI-compatible (local test)"}},
    "n8n-nodes-base.telegram": {"telegramApi": {"id": "mockTelegram0001", "name": "Mock Telegram (local test)"}},
    "n8n-nodes-base.emailSend": {"smtp": {"id": "mockSmtp00000001", "name": "Mock SMTP (local test)"}},
}


def test_copy(wf_dict, test_id, suffix="TEST"):
    t = copy.deepcopy(wf_dict)
    t["id"] = test_id
    t["name"] = f"[{suffix}] " + t["name"]
    for n in t["nodes"]:
        if n["type"] in CREDS:
            n["credentials"] = copy.deepcopy(CREDS[n["type"]])
    return t


def add_manual(t, target):
    """The n8n CLI 'execute' command needs a Manual Trigger; test copies get one next to the schedule."""
    t["nodes"].append({"parameters": {}, "id": nid(t["id"], "manual"), "name": "TEST manual start",
                       "type": "n8n-nodes-base.manualTrigger", "typeVersion": 1, "position": [-400, 260]})
    t["connections"]["TEST manual start"] = {"main": [[{"node": target, "type": "main", "index": 0}]]}


def add_webhook_start(t, target, path):
    """LangChain nodes refuse to run under the CLI 'execute' command (license provider not set),
    so test copies can also be started through a published test webhook in the running server."""
    t["nodes"].append({"parameters": {"path": path, "responseMode": "lastNode", "options": {}},
                       "id": nid(t["id"], "hook"), "name": "TEST webhook start", "webhookId": nid(t["id"], "hookid"),
                       "type": "n8n-nodes-base.webhook", "typeVersion": 2.1, "position": [-400, 460]})
    t["connections"]["TEST webhook start"] = {"main": [[{"node": target, "type": "main", "index": 0}]]}


def node_by(t, name):
    return next(n for n in t["nodes"] if n["name"] == name)


def write(name, data):
    (OUT / name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8", newline="\n")


LAYOUT = {
    "lead": {
        "Sticky Note main": (-800, -440, 560, 1060), "Sticky Note intake": (-200, -200, 880, 460),
        "Sticky Note ai": (700, -200, 560, 620), "Sticky Note out": (1280, -200, 600, 900),
        "Lead form (POST)": (-160, 40), "Settings (edit me)": (20, 40), "Validate & normalize lead": (200, 40),
        "Is the lead valid?": (380, 40), "Reply 200 (received)": (560, -60), "Reply 422 (invalid data)": (560, 160),
        "AI: score & classify lead": (760, -60), "OpenAI Chat Model": (740, 200), "Lead score schema": (920, 200),
        "Build lead record": (1100, 40), "Append lead to Google Sheet": (1340, -60), "Route by category": (1340, 200),
        "Telegram: hot lead alert": (1620, 80), "Telegram: needs manual review": (1620, 300),
        "Warm or cold: sheet only": (1620, 500),
    },
    "monitor": {
        "Sticky Note main": (-800, -440, 560, 940), "Sticky Note fetch": (-200, -200, 920, 560),
        "Sticky Note cmp": (740, -200, 560, 560), "Sticky Note alert": (1320, -200, 640, 720),
        "Every 6 hours": (-160, 40), "Ensure data table exists": (40, 40), "Pages to watch (edit me)": (240, 40),
        "Fetch page": (420, 40), "Extract current value": (600, -40), "Describe fetch error": (600, 200),
        "Tidy result": (800, -40), "Read stored values": (980, -40), "Compare with last value": (1160, -40),
        "Skip empty values": (1380, -100), "Save current value": (1580, -100), "Route by status": (1380, 160),
        "Telegram: value changed": (1800, 60), "Describe missing value": (1580, 280), "Telegram: check failed": (1800, 280),
    },
    "digest": {
        "Sticky Note main": (-800, -440, 560, 800), "Sticky Note collect": (-200, -200, 700, 460),
        "Sticky Note clean": (520, -200, 880, 460), "Sticky Note send": (1420, -200, 720, 620),
        "Every day at 7:00": (-160, 40), "Digest settings (edit me)": (20, 40), "One item per feed": (200, 40),
        "Read RSS feed": (380, 40), "Normalize articles": (560, 40), "Only the last N hours": (740, 40),
        "Remove duplicate articles": (920, 40), "Newest first": (1100, 40), "Keep the top N": (1280, 40),
        "Bundle articles": (1460, 40), "AI: write the digest": (1640, 40), "OpenAI Chat Model": (1620, 240),
        "Send to Telegram": (1960, -60), "Send by email": (1960, 160),
    },
}


def layout(w):
    for n in w.nodes:
        pos = LAYOUT[w.slug].get(n["name"])
        if pos is None:
            raise SystemExit(f"no layout for {w.slug}/{n['name']}")
        n["position"] = [pos[0], pos[1]]
        if len(pos) == 4:
            n["parameters"]["width"], n["parameters"]["height"] = pos[2], pos[3]
    return w


lead = layout(lead_intake()).dump()
mon = layout(monitor()).dump()
dig = layout(digest()).dump()
write("lead-intake.template.json", lead)
write("monitor.template.json", mon)
write("digest.template.json", dig)

# lead test: webhook path changed, Google Sheets swapped for an HTTP POST to the mock (same node name)
t = test_copy(lead, "testLeadIntake01")
node_by(t, "Lead form (POST)")["parameters"]["path"] = "lead-intake-test"
node_by(t, "Lead form (POST)")["webhookId"] = nid("lead", "webhook-id-test")
g = node_by(t, "Append lead to Google Sheet")
g.update({"type": "n8n-nodes-base.httpRequest", "typeVersion": 4.4, "parameters": {
    "method": "POST", "url": "http://127.0.0.1:8787/sheets/append", "sendBody": True,
    "specifyBody": "json", "jsonBody": "={{ JSON.stringify($json) }}", "options": {}}})
write("lead-intake.test.json", t)

# monitor test: mock pages + one real public scraping sandbox page
t = test_copy(mon, "testMonitor00001")
node_by(t, "Pages to watch (edit me)")["parameters"]["jsCode"] = PAGES_TEST
add_manual(t, "Ensure data table exists")
add_webhook_start(t, "Ensure data table exists", "test-monitor")
write("monitor.test.json", t)

# digest test A: mock feeds (with a duplicate, an old item and a 404 feed)
t = test_copy(dig, "testDigestMock01", "TEST mock feeds")
s = node_by(t, "Digest settings (edit me)")["parameters"]["assignments"]["assignments"]
next(a for a in s if a["name"] == "feeds")["value"] = json.dumps(FEEDS_TEST)
next(a for a in s if a["name"] == "telegram_chat_id")["value"] = "424242"
next(a for a in s if a["name"] == "email_to")["value"] = "owner@example.test"
add_manual(t, "Digest settings (edit me)")
add_webhook_start(t, "Digest settings (edit me)", "test-digest-mock")
write("digest.test-mock.json", t)

# digest test B: the template's real public feeds, LLM/Telegram/SMTP still mocked
t = test_copy(dig, "testDigestReal01", "TEST real feeds")
s = node_by(t, "Digest settings (edit me)")["parameters"]["assignments"]["assignments"]
next(a for a in s if a["name"] == "telegram_chat_id")["value"] = "424242"
next(a for a in s if a["name"] == "email_to")["value"] = "owner@example.test"
add_manual(t, "Digest settings (edit me)")
add_webhook_start(t, "Digest settings (edit me)", "test-digest-real")
write("digest.test-real.json", t)

# template copies with ids so they can be imported for the screenshots
for fname, d, i in (("lead-intake.import.json", lead, "tplLeadIntake001"), ("monitor.import.json", mon, "tplMonitor000001"),
                    ("digest.import.json", dig, "tplDigest0000001")):
    x = copy.deepcopy(d)
    x["id"] = i
    write(fname, x)
print("ok")
