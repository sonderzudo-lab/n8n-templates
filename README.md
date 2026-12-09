# n8n templates

three n8n workflows i use as templates for client work. just import and plug your own credentials

| template | what it does | creds you need |
|---|---|---|
| [lead intake with ai qualification](lead-intake-ai-qualification/) | form posts a lead, it gets cleaned and checked, an llm scores it 0-100, everything goes to google sheets and the hot ones ping you on telegram. bad requests get a 422 | openai (or any compatible api), google sheets, telegram |
| [website and price change monitor](website-price-change-monitor/) | every 6h it reads one value per page with a css selector and only pings you on telegram when it changes (old vs new). also tells you when a page or selector breaks | telegram |
| [daily rss digest with ai summary](daily-rss-ai-digest/) | every morning it reads your feeds, keeps the last 24h, kills duplicates and an llm writes a short digest in whatever language you want. goes to telegram and email | openai (or compatible), telegram and/or smtp |

only core nodes, no community stuff. setup notes are inside the canvas as sticky notes. works with openai or anything openai compatible, local ollama included

each folder has
- `workflow.json` the workflow itself, no creds no ids no personal data. import it with *import from file* or just paste it on the canvas
- `README.md` what it does and how to set it up
- `canvas.png` screenshot of the flow

`RESULTS.md` has what i actually ran to test these and what i couldnt test. `_testing/` is the test setup (fake services, the script that builds the workflows, the test copies and the log of the last run)

## about ai

heads up i built these with help from ai tools (mostly claude code). every flow was still run end to end on a real n8n before landing here and the stuff that wasnt tested is written down in `RESULTS.md`

## em portugues

tres templates de n8n prontos pra importar: lead com nota por ia, monitor de preco ou mudanca em site e resumo diario de rss feito por ia. so nos nativos do n8n, as notas de configuracao tao dentro do canvas e funciona com openai ou qualquer api compativel, ollama local incluso. fiz com ajuda de ferramentas de ia mas testei tudo antes de subir

license: MIT
