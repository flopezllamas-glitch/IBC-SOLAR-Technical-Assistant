import re,time,threading,unicodedata
from collections import defaultdict,deque
from flask import Flask,request,jsonify
from flask_cors import CORS
app=Flask(__name__)
CORS(app,resources={r'/api/ask':{'origins':['https://flopezllamas-glitch.github.io']}})
LOCK=threading.Lock();RATE=defaultdict(deque)
MODELS=['SUN2000-3K-LB0','SUN2000-3.68K-LB0','SUN2000-4K-LB0','SUN2000-4.6K-LB0','SUN2000-5K-LB0','SUN2000-6K-LB0']
MANUAL='Huawei Serie SUN2000-(3K-6K)-LB0, Manual del usuario, ed. 07 (30/06/2026)'
def norm(s):
 s=unicodedata.normalize('NFKD',str(s).lower());return ''.join(c for c in s if not unicodedata.combining(c))
def src(page,section='9 Especificaciones técnicas'):return {'manual':MANUAL,'page':page,'pdf_page':page+7,'section':section}
@app.get('/')
def home():return jsonify(status='online',mode='piloto_publico_sin_password',manuals_downloadable=False)
@app.get('/health')
def health():return jsonify(status='ok',version='pilot-public-1')
@app.post('/api/ask')
def ask():
 # Basic best-effort per-worker limiter; public endpoint is not private.
 ip=request.remote_addr or 'unknown';now=time.monotonic()
 with LOCK:
  h=RATE[ip]
  while h and now-h[0]>60:h.popleft()
  if len(h)>=10:return jsonify(error='Límite de consultas alcanzado. Espera un minuto.'),429
  h.append(now)
 d=request.get_json(silent=True) or {}
 if not isinstance(d,dict) or any(not isinstance(d.get(k),str) or not d[k].strip() for k in ('product','manufacturer','model','question')):return jsonify(error='Faltan campos obligatorios'),400
 model=d['model'].strip().upper();q=norm(d['question'])
 if len(q)>350:return jsonify(error='Pregunta demasiado larga'),400
 if model not in MODELS or norm(d['manufacturer'])!='huawei' or norm(d['product']) not in ('inversor','inverter'):return jsonify(status='unverified',answer='No existe ficha pública validada para el modelo seleccionado.',source=None)
 if 'potencia' in q and ('nominal' in q or 'salida' in q) and not any(x in q for x in ('entrada','aparente','activa maxima','isla')):
  v=dict(zip(MODELS,['3000 W','3680 W','4000 W','4600 W','5000 W','6000 W']))[model]
  return jsonify(status='documented',answer=f'{model}: potencia de salida nominal = {v}.',source=src(89))
 if 'proteccion ip' in q or 'grado ip' in q or 'ip66' in q:return jsonify(status='documented',answer=f'{model}: grado de protección IP66.',source=src(93))
 if 'mppt' in q:return jsonify(status='documented',answer=f'{model}: 2 circuitos MPPT.',source=src(88))
 if re.search(r'\b(led|indicador|indicadores|luces|luz)\b',q) and any(x in q for x in ('rojo','roja','parpade','fallo')):
  page=77
  if 'parpade' in q or 'intermitente' in q:ans='El parpadeo rojo rápido de LED1 o LED2 indica una alarma del entorno de CC o CA, respectivamente. Comprueba cuál parpadea y el código de alarma.'
  elif 'led3' in q or 'todos' in q or 'tres' in q:
   page=78;ans='Si LED1, LED2 y LED3 están en rojo fijo, el manual indica defecto de hardware y sustitución del inversor. Contacta con soporte cualificado.'
  else:ans='LED1 y LED2 en rojo fijo indican un fallo. El parpadeo rojo rápido indica alarma del entorno de CC o CA. Indica qué LED está rojo y si está fijo o parpadea.'
  return jsonify(status='documented',answer=ans,source=src(page,'7.1 Tabla 7-1 Indicadores LED'))
 return jsonify(status='unverified',answer='No hay una respuesta verificada en las fichas públicas disponibles para esta pregunta. Contacta con soporte técnico.',source=None)
@app.after_request
def security_headers(r):
 r.headers['Cache-Control']='no-store';r.headers['X-Content-Type-Options']='nosniff';r.headers['Referrer-Policy']='no-referrer';return r
