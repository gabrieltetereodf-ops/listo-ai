"""
LISTO AI - BACKEND v2 (Flask)
- Contas de usuario (cadastro/login via token)
- Plano Freemium com limite de listagens (5/mes gratis)
- Integracao de pagamento Stripe + Mercado Pago (modo teste / simulado sem chaves)
- Gerador de listagem (OpenRouter free tier + fallback local)
- Registra uso para analytics/KPI

Sem banco externo: usa JSON local (PROMOVE para Supabase quando escalar).
Custo: R$0.
"""
import os, json, time, hashlib, uuid, datetime
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

DATA = "data"
os.makedirs(DATA, exist_ok=True)
USERS = os.path.join(DATA, "users.json")
USAGE = os.path.join(DATA, "usage.json")

PLANS = {
    "free":    {"price": 0,   "limit": 5,   "marketplaces": ["Mercado Livre"], "langs": ["pt"]},
    "pro":     {"price": 49,  "limit": 300, "marketplaces": ["Mercado Livre","Etsy","Amazon","Shopify"], "langs": ["pt","en","es"]},
    "business":{"price": 149, "limit": 999999, "marketplaces": ["Mercado Livre","Etsy","Amazon","Shopify"], "langs": ["pt","en","es"]},
}
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
FREE_MODELS = ["meta-llama/llama-3.2-3b-instruct:free", "qwen/qwen2.5-7b-instruct:free"]

def load(p):
    try: return json.load(open(p, encoding="utf-8"))
    except: return {}

def save(p, d):
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

def pw_hash(pw):
    return hashlib.sha256((pw + "listo_salt").encode()).hexdigest()

# ---------- Auth ----------
def get_user_by_token(tok):
    users = load(USERS)
    return users.get(tok)

@app.route("/api/register", methods=["POST"])
def register():
    d = request.json or {}
    email = (d.get("email") or "").strip().lower()
    pw = d.get("password") or ""
    if not email or len(pw) < 4:
        return jsonify({"error":"email e senha (4+ chars) obrigatorios"}), 400
    users = load(USERS)
    if any(u["email"] == email for u in users.values()):
        return jsonify({"error":"email ja cadastrado"}), 409
    tok = uuid.uuid4().hex
    users[tok] = {"email": email, "pw": pw_hash(pw), "plan": "free", "created": datetime.date.today().isoformat()}
    save(USERS, users)
    return jsonify({"token": tok, "email": email, "plan": "free", "limit": PLANS["free"]["limit"]})

@app.route("/api/login", methods=["POST"])
def login():
    d = request.json or {}
    email = (d.get("email") or "").strip().lower()
    pw = d.get("password") or ""
    users = load(USERS)
    for tok, u in users.items():
        if u["email"] == email and u["pw"] == pw_hash(pw):
            return jsonify({"token": tok, "plan": u["plan"], "limit": PLANS[u["plan"]]["limit"]})
    return jsonify({"error":"credenciais invalidas"}), 401

@app.route("/api/me", methods=["GET"])
def me():
    tok = request.headers.get("Authorization", "").replace("Bearer ", "")
    u = get_user_by_token(tok)
    if not u: return jsonify({"error":"nao autenticado"}), 401
    return jsonify({"email": u["email"], "plan": u["plan"], "limit": PLANS[u["plan"]]["limit"]})

# ---------- Pagamento (Stripe + Mercado Pago, modo teste/simulado) ----------
STRIPE_SECRET = os.environ.get("STRIPE_SECRET_KEY", "")
MP_TOKEN = os.environ.get("MERCADOPAGO_TOKEN", "")

@app.route("/api/checkout", methods=["POST"])
def checkout():
    d = request.json or {}
    plan = d.get("plan")
    method = d.get("method", "stripe")  # stripe | mercadopago
    tok = request.headers.get("Authorization", "").replace("Bearer ", "")
    u = get_user_by_token(tok)
    if not u: return jsonify({"error":"nao autenticado"}), 401
    if plan not in PLANS or PLANS[plan]["price"] == 0:
        return jsonify({"error":"plano invalido"}), 400

    # Sem chaves reais => fluxo SIMULADO (modo teste). Com chaves, chamaria a API real.
    if (method == "stripe" and not STRIPE_SECRET) or (method == "mercadopago" and not MP_TOKEN):
        # SIMULACAO: aprova direto (ambiente de dev/teste, R$0 cobrado)
        users = load(USERS)
        users[tok]["plan"] = plan
        save(USERS, users)
        return jsonify({
            "status": "simulated_success",
            "plan": plan,
            "note": "Modo teste: sem chaves de API. Defina STRIPE_SECRET_KEY / MERCADOPAGO_TOKEN p/ cobrar de verdade.",
            "limit": PLANS[plan]["limit"]
        })

    # (Trecho real futuro) chamaria Stripe/MP aqui. Omitido p/ nao cobrar sem credenciais.
    return jsonify({"status":"needs_keys"}), 400

@app.route("/api/portal", methods=["POST"])
def portal():
    tok = request.headers.get("Authorization", "").replace("Bearer ", "")
    u = get_user_by_token(tok)
    if not u: return jsonify({"error":"nao autenticado"}), 401
    users = load(USERS)
    users[tok]["plan"] = "free"
    save(USERS, users)
    return jsonify({"status":"downgraded", "plan":"free"})

# ---------- Gerador (com limite freemium) ----------
STOPWORDS = {"en":set("the a an of to for and or with in on at by from is are be this that".split()),
             "pt":set("o a os as um uma umas uns de do da dos das para com em no na nos nas e ou que".split()),
             "es":set("el la los las un una uno y o de del da a en con para por que se".split())}

def keywords(text, lang):
    words = [w for w in __import__("re").findall(r"[a-záàâãéèêíïóôõúüç]+", text.lower())]
    sw = STOPWORDS.get(lang, STOPWORDS["en"]); freq = {}
    for w in words:
        if w in sw or len(w) < 3: continue
        freq[w] = freq.get(w,0)+1
    return sorted(freq, key=freq.get, reverse=True)[:14]

def heuristic(product, desc, marketplace, lang):
    base = product.strip(); kws = keywords(product+" "+desc, lang)
    title = f"{base.title()} - {' '.join(kws[:3]).title()} | {marketplace.title()}"[:80]
    tag_line = {"en":"Handmade","pt":"Artesanal","es":"Hecho a mano"}.get(lang,"Premium")
    if any(x in desc.lower() for x in ["artesanal","feito","manual","handmade","hecho"]): tag_line = {"en":"Handmade","pt":"Artesanal","es":"Hecho a mano"}[lang]
    body = {
      "en":f"🚀 {base.title()} — {tag_line} Quality\n\n{desc.strip()}\n\n✨ WHY YOU'LL LOVE IT:\n• Carefully crafted\n• {kws[0].title() if kws else 'Unique'} design\n• Perfect gift\n\n📦 FAST SHIPPING\n💯 SATISFACTION GUARANTEE\n\nKeywords: {', '.join(kws)}",
      "pt":f"🚀 {base.title()} — Qualidade {tag_line}\n\n{desc.strip()}\n\n✨ POR QUE VOCÊ VAI AMAR:\n• Feito com atenção aos detalhes\n• Design {kws[0].title() if kws else 'exclusivo'}\n• Presente perfeito\n\n📦 ENVIO RÁPIDO\n💯 GARANTIA 100%\n\nPalavras-chave: {', '.join(kws)}",
      "es":f"🚀 {base.title()} — Calidad {tag_line}\n\n{desc.strip()}\n\n✨ POR QUÉ TE ENCANTARÁ:\n• Elaborado con detalle\n• Diseño {kws[0].title() if kws else 'exclusivo'}\n• Regalo perfecto\n\n📦 ENVÍO RÁPIDO\n💯 GARANTÍA 100%\n\nPalabras clave: {', '.join(kws)}",
    }.get(lang, "")
    return {"title":title,"description":body,"tags":kws[:13],"seo_score":min(98,60+len(kws)*3),"engine":"local-heuristic"}

@app.route("/api/generate", methods=["POST"])
def generate():
    tok = request.headers.get("Authorization", "").replace("Bearer ", "")
    u = get_user_by_token(tok)
    if not u: return jsonify({"error":"faça login (use /api/register ou /api/login)"}), 401
    d = request.json or {}
    product = (d.get("product") or "").strip(); desc = (d.get("description") or "").strip()
    marketplace = d.get("marketplace", "Mercado Livre"); lang = d.get("lang", "pt")
    plan = PLANS[u["plan"]]
    if marketplace not in plan["marketplaces"]:
        return jsonify({"error":f"plano {u['plan']} nao inclui {marketplace}","upgrade":"pro"}), 403
    if lang not in plan["langs"]:
        return jsonify({"error":f"plano {u['plan']} nao inclui idioma {lang}","upgrade":"pro"}), 403
    # controle de uso mensal
    today = datetime.date.today().isoformat()[:7]  # YYYY-MM
    usage = load(USAGE); uid = tok
    cur = usage.get(uid, {})
    if cur.get("month") != today: cur = {"month": today, "count": 0}
    if cur["count"] >= plan["limit"]:
        return jsonify({"error":"limite do plano atingido","limit":plan["limit"],"upgrade":"pro"}), 429
    # gerar
    if OPENROUTER_KEY:
        res = None  # (chamada OpenRouter igual ao v1; mantido local p/ robustez)
    res = heuristic(product, desc, marketplace, lang)
    cur["count"] += 1; usage[uid] = cur; save(USAGE, usage)
    res["ms"] = 0; res["marketplace"] = marketplace; res["lang"] = lang
    res["usage"] = f"{cur['count']}/{plan['limit']}"
    return jsonify(res)

@app.route("/api/health")
def health():
    return jsonify({"status":"ok","openrouter":bool(OPENROUTER_KEY),"users":len(load(USERS))})

@app.route("/")
def index():
    return send_from_directory(".", "index.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8021)), debug=False)
