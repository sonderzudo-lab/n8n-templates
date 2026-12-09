# daily rss digest with ai summary (telegram and email)

![workflow canvas](canvas.png)

every morning it reads your rss feeds, keeps only what came out in the last 24h, kills duplicates and lets an llm write a short digest with links in whatever language you want. you get it on telegram and by email

## who its for

- people who follow a ton of news sites, blogs or newsletters and want one short read a day
- teams that want a daily industry or competitor briefing in their own language (like english feeds summed up in portuguese)
- content creators pulling ideas from a fixed set of sources

## how it works

1. **every day at 7:00** schedule trigger (uses your n8n timezone)
2. **digest settings (edit me)** feed list and every option in one node: `feeds`, `language`, `hours_back`, `max_articles`, `digest_title`, `telegram_chat_id`, `email_to`
3. **one item per feed** → **read rss feed** a feed thats down or broken just gets skipped
4. **normalize articles** strips html, removes tracking params (`utm_*`, `at_*`, `ref`, `fbclid`) and trailing slashes from links, drops anything without title link or date
5. **only the last n hours** → **remove duplicate articles** (same cleaned link) → **newest first** → **keep the top n**
6. **bundle articles** → **ai: write the digest** basic llm chain + **openai chat model**. the prompt asks for plain text, max 8 stories, one link each, under 3500 chars and no made up facts
7. **send to telegram** and **send by email** run side by side. no new articles = nothing gets sent

## setup (like 10 min)

1. import it and open **digest settings (edit me)**
   - `feeds` a json array of rss/atom urls. examples are hacker news, bbc technology and the verge
   - `language` any language name like `English`, `Portuguese (Brazil)`, `Spanish`
   - `hours_back` (24), `max_articles` (25), `digest_title`
   - `telegram_chat_id` and `email_to`
2. **openai chat model** make an *openai* credential. for ollama or any other openai compatible api set the credentials **base url** (ollama is `http://localhost:11434/v1` and any text works as the key) and pick the model **by id** (like `llama3.1:8b`). *use responses api* is off on purpose so plain chat completions endpoints work
3. **send to telegram** telegram credential with the token from @BotFather
4. **send by email** smtp credential (gmail with an app password, brevo, resend, amazon ses...). change the sender address
5. delete whichever channel you dont need, hit **execute workflow** once to check it then **publish**

## what you need

- n8n 1.x or 2.x (built and tested on 2.12.2). only core nodes
- an openai key or any openai compatible endpoint
- telegram and/or smtp creds

## tweaking it

- **tone and format** edit the system message in *ai: write the digest* (bullets, one section per source, a "why it matters" line...)
- **weekly instead** set the trigger to once a week and `hours_back` to `168`
- **never repeat a story across days** switch *remove duplicate articles* to *remove items processed in previous executions* on the `link` field
- **other channels** swap the senders for slack, discord, whatsapp or a notion page
- **nicer email** ask the model for simple html and set *send by email* to html

## em portugues

todo dia de manha le teus feeds rss, fica so com o q saiu nas ultimas 24h, tira as repetidas (ate link com `utm_`) e pede pra uma llm escrever um resumo curto com links no idioma q vc quiser (tipo `Portuguese (Brazil)`). chega no telegram e por email. configura tudo no no **digest settings (edit me)** e funciona com openai ou ollama local
