# LISTO AI — Como usar e publicar

## 1. Testar AGORA no seu PC (R$0)
```bash
cd listo
pip install flask flask-cors
python app.py          # backend em http://127.0.0.1:8021
python serve.py        # front em http://localhost:8080  (proxy p/ backend)
```
Abra http://localhost:8080 — crie conta, gere listagem, clique "Assinar (teste)".

## 2. Testar no CELULAR (mesma Wi-Fi)
```bash
ipconfig   # pegue o IPv4 (ex: 192.168.15.7)
python serve.py
```
No celular abra http://192.168.15.7:8080

## 3. PUBLICAR DE GRAÇA (precisa das suas contas)
- **Front:** Cloudflare Pages (conecta o GitHub, build vazio, output `.`).
- **Back:** Render.com (Web Service Python, start `pip install -r requirements.txt && python app.py`).
- Em `config.js`, troque `window.LISTO_API` pela URL do Render.
- **Pagamento real:** defina `STRIPE_SECRET_KEY` e `MERCADOPAGO_TOKEN` nos Secrets do Render.

## 4. Automação diária (conteúdo SEO + Pinterest)
Windows Task Scheduler → tarefa 08:00 → `python scheduler.py`
Linux/Mac: `crontab -e` → `0 8 * * * cd /caminho/listo && python scheduler.py`

## Credenciais que VOCÊ precisa criar (eu não tenho acesso)
- Conta Cloudflare (email) — gratuita
- Conta Render (email) — gratuita
- Stripe / Mercado Pago (para cobrar de verdade) — grátis criar
