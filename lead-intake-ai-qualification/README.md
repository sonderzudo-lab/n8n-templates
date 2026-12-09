# lead intake with ai qualification (webhook, llm score, google sheets, telegram)

![workflow canvas](canvas.png)

grabs leads from any site form, cleans and checks them, lets an llm score each one from 0 to 100, saves every lead to google sheets and pings you on telegram when a hot one shows up. if the ai cant score a lead it doesnt get lost, it gets flagged for you to look at

## who its for

- agencies freelancers and small businesses getting leads from a site, landing page or typeform / tally / webflow form
- sales teams that wanna answer the best leads first without paying for a crm add-on
- anyone who wants the ai step running on a local model (ollama, lm studio) or some cheap openai compatible api

## how it works

1. **lead form (POST)** webhook gets the form as json or `application/x-www-form-urlencoded`
2. **settings (edit me)** your business description, ideal customer, score thresholds and telegram chat id all live in one node
3. **validate & normalize lead** trims spaces, lowercases the email, keeps only digits and `+` in the phone, takes english and portuguese field names (`name`/`nome`, `phone`/`telefone`/`whatsapp`, `company`/`empresa`, `message`/`mensagem`) and checks a hidden honeypot field (`website_url`) to catch bots
4. **is the lead valid?** bad requests get **http 422** with the list of errors. good ones get **http 200** right away so nobody waits on the ai
5. **ai: score & classify lead** basic llm chain + **openai chat model** + **structured output parser** gives back `score`, `intent`, `summary` and `next_step`. only the email *domain* goes to the model not the full address
6. **build lead record** turns the score into `hot`, `warm` or `cold` with your thresholds, or `needs_review` when the ai step failed (it retries once first then the red error output kicks in)
7. **append lead to google sheet** every lead gets saved
8. **route by category** hot and `needs_review` go to telegram. warm and cold just get logged

## setup (like 10 min)

1. import it and open **settings (edit me)**
   - `business_description` and `ideal_customer` one or two sentences each. this is what the ai scores against
   - `hot_threshold` (default 70) and `warm_threshold` (default 40)
   - `telegram_chat_id` send a msg to your bot and grab the chat id from `https://api.telegram.org/bot<token>/getUpdates` or use @userinfobot
2. **openai chat model** make an *openai* credential
   - openai: paste your key and keep `gpt-4o-mini` (cheap and more than enough here)
   - ollama / lm studio / openrouter / groq: same credential but set **base url** (ollama is `http://localhost:11434/v1` and any text works as the key) then pick the model **by id** like `llama3.1:8b` or `qwen2.5:7b`. *use responses api* is off on purpose so plain chat completions endpoints work
3. **append lead to google sheet** connect google, pick the spreadsheet and the tab. put this header row in the tab
   `received_at, name, email, phone, company, source, message, score, category, intent, summary, next_step, ai_error`
4. **telegram: hot lead alert** and **telegram: needs manual review** make a telegram credential with the token from @BotFather
5. **publish** it and point your form to the **production** webhook url (`.../webhook/lead-intake`)

test it

```bash
curl -X POST https://YOUR-N8N/webhook/lead-intake \
  -H 'Content-Type: application/json' \
  -d '{"name":"Ana","email":"ana@example.com","company":"Example Co","message":"We have budget for an automation project this month"}'
```

you should get `{"ok":true,"message":"Thanks! We received your request."}`. no valid email = `422` with `{"ok":false,"errors":[...]}`

## what you need

- n8n 1.x or 2.x (built and tested on 2.12.2). only core nodes
- an openai key **or** any openai compatible endpoint (ollama, lm studio, openrouter, groq...)
- google sheets and telegram creds

## tweaking it

- **scoring** edit the system message in *ai: score & classify lead* or add fields to *lead score schema* (like `budget_range` or `language`) and to the sheet header
- **required fields** change `REQUIRED` at the top of *validate & normalize lead*
- **other channels** swap telegram for slack, email, whatsapp (evolution api / cloud api) or a crm node (hubspot, pipedrive). warm leads can go to an email list from the *warm or cold* output
- **form reply** change the json in *reply 200 (received)* or make it redirect to a thank you page
- **privacy** if you dont want lead data going to a cloud model just use ollama

## em portugues

recebe lead de qualquer formulario por webhook, limpa e confere os dados (aceita `nome`, `telefone`, `empresa`, `mensagem`) e ja responde o formulario na hora. uma llm (openai ou qualquer api compativel, ollama local incluso) da nota de 0 a 100 pra cada lead. todo lead vai pra uma planilha no google sheets e os quentes, ou os q a ia nao conseguiu avaliar, chegam no telegram. configura tudo no no **settings (edit me)**
