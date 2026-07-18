"""
LISTO AI - MVP backend (Flask)
Gera listagem otimizada por SEO para marketplaces (Etsy, Mercado Livre, Amazon, Shopify)
a partir de titulo + descricao do produto + marketplace alvo + idioma.

Modelo: 
  - Tenta OpenRouter (free tier) se OPENROUTER_API_KEY definida.
  - Fallback: gerador heuristico local (zero custo, funciona offline).
Sem dependencia de API de marketplace (entrega texto + imagem, vendedor cola).
"""
import os, json, re, hashlib, time, random
from flask import Flask, request, jsonify, send_from_directory, render_template_string
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
FREE_MODELS = ["meta-llama/llama-3.2-3b-instruct:free", "qwen/qwen2.5-7b-instruct:free"]

# ---------- Gerador heuristico local (fallback, custo zero) ----------
STOPWORDS = {
    "en": set("the a an of to for and or with in on at by from is are be this that".split()),
    "pt": set("o a os as um uma umas uns de do da dos das para com em no na nos nas e ou que".split()),
    "es": set("el la los las un una uno y o de del da a en con para por que se".split()),
}

def keywords(text, lang):
    words = re.findall(r"[a-záàâãéèêíïóôõúüç]+", text.lower())
    sw = STOPWORDS.get(lang, STOPWORDS["en"])
    freq = {}
    for w in words:
        if w in sw or len(w) < 3: continue
        freq[w] = freq.get(w, 0) + 1
    return sorted(freq, key=freq.get, reverse=True)[:14]

def heuristic_listing(product, desc, marketplace, lang):
    base = product.strip()
    kws = keywords(product + " " + desc, lang)
    # Titulo SEO: produto + 3-4 palavras-chave + marketplace hint
    title_tail = " ".join(kws[:3]).title()
    title = f"{base.title()} - {title_tail} | {marketplace.title()}"
    title = title[:80]

    tag_line = {
        "en": "Handmade" if "handmade" in desc.lower() or "art" in desc.lower() else "Premium",
        "pt": "Artesanal" if any(x in desc.lower() for x in ["artesanal","feito","manual"]) else "Premium",
        "es": "Hecho a mano" if any(x in desc.lower() for x in ["artesanal","hecho","manual"]) else "Premium",
    }.get(lang, "Premium")

    desc_templates = {
        "en": f"""🚀 {base.title()} — {tag_line} Quality

{desc.strip()}

✨ WHY YOU'LL LOVE IT:
• Carefully crafted with attention to detail
• {kws[0].title() if kws else 'Unique'} design that stands out
• Perfect gift for any occasion

📦 FAST SHIPPING & SAFE PACKAGING
💯 100% SATISFACTION GUARANTEE

Keywords: {', '.join(kws)}

Order now and elevate your style with {base.title()}!""",
        "pt": f"""🚀 {base.title()} — Qualidade {tag_line}

{desc.strip()}

✨ POR QUE VOCÊ VAI AMAR:
• Feito com atenção aos mínimos detalhes
• Design {kws[0].title() if kws else 'exclusivo'} que se destaca
• Presente perfeito para qualquer ocasião

📦 ENVIO RÁPIDO E EMBALAGEM SEGURA
💯 GARANTIA DE 100% SATISFAÇÃO

Palavras-chave: {', '.join(kws)}

Peça agora e eleve seu estilo com {base.title()}!""",
        "es": f"""🚀 {base.title()} — Calidad {tag_line}

{desc.strip()}

✨ POR QUÉ TE ENCANTARÁ:
• Elaborado con atención al detalle
• Diseño {kws[0].title() if kws else 'exclusivo'} que destaca
• Regalo perfecto para cualquier ocasión

📦 ENVÍO RÁPIDO Y EMBALAJE SEGURO
💯 GARANTÍA DE 100% SATISFACCIÓN

Palabras clave: {', '.join(kws)}

¡Pide ahora y eleva tu estilo con {base.title()}!""",
    }
    body = desc_templates.get(lang, desc_templates["en"])
    tags = kws[:13]
    return {
        "title": title,
        "description": body,
        "tags": tags,
        "seo_score": min(98, 60 + len(kws)*3),
        "engine": "local-heuristic",
    }

# ---------- OpenRouter (free tier) ----------
def llm_listing(product, desc, marketplace, lang):
    import urllib.request
    prompt = f"""You are an expert e-commerce SEO copywriter. Write a high-converting marketplace listing.
Product: {product}
Seller note: {desc}
Target marketplace: {marketplace}
Language: {lang}

Return ONLY valid JSON:
{{"title": "<80 chars SEO title>", "description": "<rich bullet description with emojis>", "tags": ["14 keyword tags"]}}"""
    payload = json.dumps({
        "model": FREE_MODELS[0],
        "messages": [{"role":"user","content":prompt}],
        "response_format": {"type":"json_object"},
    }).encode()
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
        data=payload, headers={
            "Authorization": f"Bearer {OPENROUTER_KEY}",
            "Content-Type":"application/json",
            "HTTP-Referer":"https://listoai.app",
        })
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.load(r)
        c = data["choices"][0]["message"]["content"]
        obj = json.loads(c)
        obj["seo_score"] = 95
        obj["engine"] = "openrouter-free"
        return obj
    except Exception:
        return None

@app.route("/")
def index():
    return send_from_directory(".", "index.html")

@app.route("/api/generate", methods=["POST"])
def generate():
    d = request.json or {}
    product = (d.get("product") or "").strip()
    desc = (d.get("description") or "").strip()
    marketplace = d.get("marketplace", "Etsy")
    lang = d.get("lang", "pt")
    if not product:
        return jsonify({"error":"Informe o produto"}), 400

    start = time.time()
    result = None
    if OPENROUTER_KEY:
        result = llm_listing(product, desc, marketplace, lang)
    if not result:
        result = heuristic_listing(product, desc, marketplace, lang)
    result["ms"] = int((time.time()-start)*1000)
    result["marketplace"] = marketplace
    result["lang"] = lang
    return jsonify(result)

@app.route("/api/health")
def health():
    return jsonify({"status":"ok","openrouter":bool(OPENROUTER_KEY),"free_models":FREE_MODELS})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8011)), debug=False)
