// test-only mock services for the n8n template runs. Runs inside the scratch container
// HTTP on 127.0.0.1:8787: fake OpenAI-compatible chat API, fake Telegram Bot API,
// fake product pages and fake RSS feeds. SMTP sink on 127.0.0.1:2525
const http = require('http');
const net = require('net');
const fs = require('fs');

const LOG = '/tmp/mock.log';
const log = (kind, data) => fs.appendFileSync(LOG, JSON.stringify({ t: new Date().toISOString(), kind, data }) + '\n');

const prices = { 'product-1': 'R$ 199,90', 'product-2': 'R$ 89,00' };

function productPage(id) {
  const price = prices[id];
  return `<!doctype html><html><head><title>Product ${id}</title></head><body>
<h1 class="product-title">Demo product ${id}</h1>
${price ? `<p class="price">${price}</p>` : '<p class="unavailable">Out of stock</p>'}
<span class="sku">SKU-${id}</span></body></html>`;
}

function rss(name, items) {
  const body = items.map(i => `<item><title>${i.title}</title><link>${i.link}</link>
<pubDate>${new Date(Date.now() - i.hoursAgo * 3600e3).toUTCString()}</pubDate>
<description>${i.desc}</description></item>`).join('\n');
  return `<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>${name}</title>
<link>https://example.com/${name}</link><description>${name} test feed</description>
${body}</channel></rss>`;
}

const feeds = {
  'tech.xml': rss('tech', [
    { title: 'Open-source model tops coding benchmark', link: 'https://news.example.com/ai/model-benchmark?utm_source=rss', hoursAgo: 2, desc: 'A new open-weights model beats larger rivals on a public coding benchmark.' },
    { title: 'Browser vendor ships faster JavaScript engine', link: 'https://news.example.com/web/js-engine/', hoursAgo: 6, desc: 'The update cuts page load time by around 15 percent in lab tests.' },
    { title: 'Old story that should be filtered out', link: 'https://news.example.com/old/story', hoursAgo: 50, desc: 'Published two days ago.' },
  ]),
  'business.xml': rss('business', [
    { title: 'Open-source model tops coding benchmark', link: 'https://news.example.com/ai/model-benchmark', hoursAgo: 3, desc: 'Same story, syndicated by a second feed (duplicate).' },
    { title: 'Central bank holds interest rate', link: 'https://biz.example.com/rates/hold', hoursAgo: 10, desc: 'The committee kept the benchmark rate unchanged and signalled caution.' },
    { title: 'Small businesses adopt automation tools', link: 'https://biz.example.com/smb/automation', hoursAgo: 20, desc: 'A survey says 4 in 10 small firms now automate at least one process.' },
  ]),
};

function leadAnswer(prompt) {
  const p = prompt.toLowerCase();
  let score = 25, intent = 'just browsing';
  if (p.includes('budget') || p.includes('orçamento')) { score = 88; intent = 'ready to buy'; }
  else if (p.includes('quote') || p.includes('pricing') || p.includes('preço')) { score = 55; intent = 'comparing options'; }
  return { score, intent, summary: `Mock AI summary (score ${score}).`, next_step: score >= 70 ? 'Call within 1 hour' : 'Add to nurture sequence' };
}

function chatReply(body) {
  const all = (body.messages || []).map(m => typeof m.content === 'string' ? m.content : JSON.stringify(m.content)).join('\n');
  if (all.includes('MOCK_FAIL')) return { error: true };
  if (all.includes('qualify inbound sales leads')) {
    // score only the lead's own message, not the system prompt
    const user = (body.messages || []).filter(m => m.role === 'user').map(m => String(m.content)).join('\n');
    const msg = (user.split('Message:')[1] || '').split('You must format')[0];
    return { text: '```json\n' + JSON.stringify({ output: leadAnswer(msg) }, null, 2) + '\n```' };
  }
  const n = (all.match(/Link: /g) || []).length;
  return { text: `MOCK DIGEST: ${n} articles received.\n\n- Open-source model tops coding benchmark\n- Browser vendor ships faster JavaScript engine\n- Central bank holds interest rate\n- Small businesses adopt automation tools` };
}

function send(res, code, type, payload) {
  res.writeHead(code, { 'content-type': type });
  res.end(typeof payload === 'string' ? payload : JSON.stringify(payload));
}

http.createServer((req, res) => {
  let raw = '';
  req.on('data', c => (raw += c));
  req.on('end', () => {
    const url = new URL(req.url, 'http://x');
    let body = {};
    try { body = raw ? JSON.parse(raw) : {}; } catch { body = { raw }; }

    if (url.pathname.endsWith('/chat/completions')) {
      log('llm.request', { model: body.model, stream: body.stream, messages: body.messages });
      const r = chatReply(body);
      if (r.error) return send(res, 500, 'application/json', { error: { message: 'mock LLM failure', type: 'server_error' } });
      log('llm.reply', r.text);
      const created = Math.floor(Date.now() / 1000);
      if (body.stream) {
        res.writeHead(200, { 'content-type': 'text/event-stream' });
        res.write(`data: ${JSON.stringify({ id: 'mock', object: 'chat.completion.chunk', created, model: body.model, choices: [{ index: 0, delta: { role: 'assistant', content: r.text }, finish_reason: null }] })}\n\n`);
        res.write(`data: ${JSON.stringify({ id: 'mock', object: 'chat.completion.chunk', created, model: body.model, choices: [{ index: 0, delta: {}, finish_reason: 'stop' }], usage: { prompt_tokens: 10, completion_tokens: 10, total_tokens: 20 } })}\n\n`);
        return res.end('data: [DONE]\n\n');
      }
      return send(res, 200, 'application/json', {
        id: 'mock', object: 'chat.completion', created, model: body.model,
        choices: [{ index: 0, message: { role: 'assistant', content: r.text }, finish_reason: 'stop' }],
        usage: { prompt_tokens: 10, completion_tokens: 10, total_tokens: 20 },
      });
    }
    if (url.pathname.endsWith('/models')) return send(res, 200, 'application/json', { object: 'list', data: [{ id: 'mock-model', object: 'model' }] });

    const tg = url.pathname.match(/^\/bot([^/]+)\/(\w+)$/);
    if (tg) {
      log('telegram.' + tg[2], body);
      // rough version of Telegram's own entity check, so broken HTML/Markdown fails here as it would there
      const text = String(body.text || '');
      const badHtml = body.parse_mode === 'HTML' && (/<(?!\/?(b|i|u|s|a|em|strong|code|pre)[\s>])/i.test(text) || /&(?!(amp|lt|gt|quot|#\d+);)/.test(text));
      const badMd = body.parse_mode === 'Markdown' && ((text.match(/_/g) || []).length % 2 === 1 || (text.match(/\*/g) || []).length % 2 === 1);
      if (badHtml || badMd) {
        log('telegram.rejected', 'can\'t parse entities');
        return send(res, 400, 'application/json', { ok: false, error_code: 400, description: "Bad Request: can't parse entities" });
      }
      return send(res, 200, 'application/json', { ok: true, result: { message_id: Date.now() % 100000, date: Math.floor(Date.now() / 1000), chat: { id: Number(body.chat_id) || 0, type: 'private' }, text: body.text } });
    }

    if (url.pathname === '/sheets/append') { log('sheets.append', body); return send(res, 200, 'application/json', { ok: true }); }

    const prod = url.pathname.match(/^\/shop\/(product-\d+)$/);
    if (prod) { log('page.get', prod[1]); return send(res, 200, 'text/html; charset=utf-8', productPage(prod[1])); }
    if (url.pathname === '/shop/broken') return send(res, 503, 'text/plain', 'Service Unavailable');

    if (url.pathname === '/admin/price') {
      const id = url.searchParams.get('id'); const v = url.searchParams.get('value');
      if (v === '') delete prices[id]; else prices[id] = v;
      log('admin.price', { id, v });
      return send(res, 200, 'application/json', prices);
    }

    const feed = url.pathname.match(/^\/feeds\/(.+)$/);
    if (feed && feeds[feed[1]]) { log('feed.get', feed[1]); return send(res, 200, 'application/rss+xml', feeds[feed[1]]); }
    if (feed) return send(res, 404, 'text/plain', 'no such feed');

    send(res, 404, 'text/plain', 'not found');
  });
}).listen(8787, '127.0.0.1', () => log('start', 'http 8787'));

// minimal SMTP sink: accepts any message and logs it
net.createServer(sock => {
  let data = false, buf = '', msg = '';
  sock.write('220 mock.smtp ESMTP\r\n');
  sock.on('data', chunk => {
    buf += chunk.toString();
    let i;
    while ((i = buf.indexOf('\r\n')) >= 0) {
      const line = buf.slice(0, i); buf = buf.slice(i + 2);
      if (data) {
        if (line === '.') { data = false; log('smtp.message', msg); msg = ''; sock.write('250 OK queued\r\n'); }
        else msg += line + '\n';
        continue;
      }
      const cmd = line.slice(0, 4).toUpperCase();
      if (cmd === 'EHLO') sock.write('250-mock.smtp\r\n250-AUTH PLAIN LOGIN\r\n250 OK\r\n');
      else if (cmd === 'HELO') sock.write('250 mock.smtp\r\n');
      else if (cmd === 'AUTH') sock.write('235 Authentication successful\r\n');
      else if (cmd === 'DATA') { data = true; sock.write('354 End with .\r\n'); }
      else if (cmd === 'QUIT') { sock.write('221 Bye\r\n'); sock.end(); }
      else sock.write('250 OK\r\n');
    }
  });
  sock.on('error', () => {});
}).listen(2525, '127.0.0.1');
