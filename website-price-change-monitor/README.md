# website and price change monitor (html extract, data table, telegram alerts)

![workflow canvas](canvas.png)

watches any value on any page (price, stock label, headline, version number, whatever) and sends you a telegram msg **only when it changes** with the old and new value side by side. last values live in an n8n **data table** so no database no spreadsheet and no paid scraping service

## who its for

- people and resellers tracking competitor or supplier prices
- ecommerce teams checking their own product pages for broken prices or stock labels
- anyone who wants to know when a page changes: job boards, public notices, release pages

## how it works

1. **every 6 hours** schedule trigger
2. **ensure data table exists** makes the `page_monitor_values` table on the first run (`key, name, url, value, checked_at`) and reuses it after that
3. **pages to watch (edit me)** a short list with `name`, `url` and the css `selector` of whatever holds the value
4. **fetch page** http request with a browser-like user agent, 30s timeout and one retry. a page that fails (timeout, 4xx, 5xx) goes out the red error output so one dead url doesnt kill the rest
5. **extract current value** html node reads the selector text
6. **read stored values** → **compare with last value** each value gets `changed`, `unchanged`, `first_seen` or `not_found`
7. **save current value** upserts the new value. empty values never get saved so a broken selector doesnt wipe the last good one
8. **route by status** `changed` sends *change detected* with old and new. `not_found` and fetch errors send *could not check* with the reason. `first_seen` and `unchanged` stay quiet

## setup (like 5 min)

1. import it
2. open **pages to watch (edit me)** and swap the two examples (they point to books.toscrape.com which is a site made for scraping practice). to grab a selector in chrome: right click the value > *inspect* > right click the highlighted element > *copy* > *copy selector*. short class selectors like `p.price` or `span.a-price-whole` hold up better
3. make a telegram credential (token from @BotFather) and pick it in **telegram: value changed** and **telegram: check failed**. swap `YOUR_TELEGRAM_CHAT_ID` in both
4. hit **execute workflow** once. the first run just stores the values (`first_seen`) and stays quiet except for pages it couldnt read
5. **publish** it

## what you need

- an n8n version with the **data table** node (built and tested on 2.12.2). only core nodes
- a telegram bot
- pages that have the value in the html. if the price gets built by javascript after load youll need a headless browser service (browserless, scrapingbee...) instead of *fetch page*

## tweaking it

- **interval** change *every 6 hours*. keep it chill and respect each sites terms
- **more values per page** add more entries with the same `url` and different `selector`s
- **only alert on price drops** drop a filter before *telegram: value changed* that compares the numbers. for prices like `R$ 1.299,90`: `{{ parseFloat($json.new_value.replace(/[^\d,]/g,'').replace(',','.')) < parseFloat($json.old_value.replace(/[^\d,]/g,'').replace(',','.')) }}`
- **other channels** swap telegram for email, slack, discord or whatsapp
- **history** add a second data table insert after *compare with last value* if you wanna keep every check not just the last one

## em portugues

monitora qualquer valor em pagina web (preco, estoque, titulo) a cada 6h e avisa no telegram so quando muda, mostrando o valor antigo e o novo. os ultimos valores ficam numa data table do proprio n8n q eh criada sozinha na primeira vez. edita a lista no no **pages to watch (edit me)** com nome, url e seletor css de cada valor. se a pagina cair ou o seletor parar de funcionar chega um aviso de "could not check"
