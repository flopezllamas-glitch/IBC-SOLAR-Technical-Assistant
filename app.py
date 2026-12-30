import os,re,json,time,unicodedata,hmac,threading
from collections import defaultdict,deque
from flask import Flask,request,jsonify
from flask_cors import CORS
import boto3
from botocore.config import Config
app=Flask(__name__)
CORS(app,resources={r'/api/ask':{'origins':['https://flopezllamas-glitch.github.io']}})
MANUAL='Serie SUN2000-(3K-6K)-LB0 Manual del usuario, ed. 07 (30/06/2026)'
MODELS=['SUN2000-3K-LB0','SUN2000-3.68K-LB0','SUN2000-4K-LB0','SUN2000-4.6K-LB0','SUN2000-5K-LB0','SUN2000-6K-LB0']
CACHE={'data':None,'until':0}
RATE=defaultdict(deque)
LOCK=threading.Lock()
def norm(s):
 s=unicodedata.normalize('NFKD',str(s).lower());return ''.join(c for c in s if not unicodedata.combining(c))
def get_index():
 if CACHE['data'] and time.time()<CACHE['until']:return CACHE['data']
 client=boto3.client('s3',endpoint_url=os.environ['B2_ENDPOINT'],aws_access_key_id=os.environ['B2_KEY_ID'],aws_secret_access_key=os.environ['B2_APPLICATION_KEY'],config=Config(signature_version='s3v4',connect_timeout=5,read_timeout=12,retries={'max_attempts':2}))
 obj=client.get_object(Bucket=os.environ.get('B2_BUCKET_NAME','ibc-solar-manuales-privado'),Key='indice_huawei_v5_privado.json')
 if obj['ContentLength']>3000000:raise ValueError('Index too large')
 data=json.loads(obj['Body'].read(3000001))
 if data.get('schema')!=1 or len(data.get('pages',[]))!=121:raise ValueError('Invalid index')
 CACHE.update(data=data,until=time.time()+300);return data
@app.get('/')
def home():return jsonify(status='online',mode='v5.1_busqueda_contextual')
@app.get('/health')
def health():return jsonify(status='ok',version='5.1')
@app.post('/api/ask')
def ask():
 # Private pilot: server-side shared access code; never store in GitHub.
 secret=os.getenv('PILOT_ACCESS_CODE','')
 supplied=request.headers.get('X-Pilot-Code','')
 if len(secret)<16 or not hmac.compare_digest(supplied,secret):
  return jsonify(error='Acceso no autorizado. Introduce el código de pruebas.'),401
 # In-memory limiter: per instance, not a substitute for gateway limits.
 ip=request.remote_addr or 'unknown'
 now=time.monotonic()
 with LOCK:
  history=RATE[ip]
  while history and now-history[0]>60:history.popleft()
  if len(history)>=12:return jsonify(error='Demasiadas consultas. Espera un minuto.'),429
  history.append(now)
 d=request.get_json(silent=True) or {}
 if not isinstance(d,dict) or any(not isinstance(d.get(k),str) or not d[k].strip() for k in ('product','manufacturer','model','question')):return jsonify(error='Faltan campos obligatorios'),400
 model=d['model'].strip().upper();q=norm(d['question'])
 if len(q)>350:return jsonify(error='Pregunta demasiado larga'),400
 if model not in MODELS or norm(d['manufacturer'])!='huawei' or norm(d['product']) not in ('inversor','inverter'):return jsonify(status='unverified',answer='No existe documentación aprobada para el modelo seleccionado.',source=None)
 if 'potencia' in q and ('nominal' in q or 'salida' in q) and not any(x in q for x in ('entrada','aparente','activa maxima','isla')):
  value=dict(zip(MODELS,['3000 W','3680 W','4000 W','4600 W','5000 W','6000 W']))[model]
  return jsonify(status='documented',answer=f'{model}: potencia de salida nominal = {value}.',source={'manual':MANUAL,'page':89,'pdf_page':96,'section':'9 Especificaciones técnicas'})
 if re.search(r'\b(led|indicador|indicadores|luces|luz)\b',q) and any(x in q for x in ('rojo','roja','parpade','fallo')):
  page=77
  if 'parpade' in q or 'intermitente' in q:answer='El parpadeo rojo rápido indica una alarma de entorno CC o CA según el indicador. Indica si es LED1 o LED2 y el código de alarma para concretar.'
  elif 'tres' in q or 'led3' in q or 'todos' in q:
   page=78;answer='Si LED1, LED2 y LED3 están en rojo fijo, el manual indica un defecto de hardware y sustitución del inversor. Contacta con soporte técnico cualificado.'
  else:answer='LED1 y LED2 en rojo fijo indican un fallo. El parpadeo rojo rápido indica una alarma de entorno CC o CA. ¿Qué LED está rojo y es fijo o intermitente?'
  return jsonify(status='documented',answer=answer,source={'manual':MANUAL,'page':page,'pdf_page':page+7,'section':'7.1 Tabla 7-1 Indicadores LED'},next_step='No manipules el equipo energizado; consulta a personal cualificado.')
 try:pages=get_index()['pages']
 except Exception:
  app.logger.exception('Private index unavailable')
  return jsonify(status='unavailable',answer='No se puede consultar el índice privado V5 de Backblaze.',source=None),503
 stop={'como','cual','para','sobre','tiene','este','esta','modelo','huawei','sun2000','inversor','donde','indica','significa','puedo','hacer'}
 terms={x for x in re.findall(r'[a-z0-9]{4,}',q) if x not in stop}
 if not terms:return jsonify(status='unverified',answer='Especifica el dato técnico que deseas consultar.',source=None)
 hits=[]
 for p in pages[7:]:
  text=p.get('text','');low=norm(text)
  # page-level ranking; prevent safety boilerplate from winning unrelated queries
  matched={t for t in terms if re.search(r'\b'+re.escape(t)+r'\b',low)}
  score=len(matched)*10
  if score<10:continue
  if p['pdf_page']<21 and not any(t in q for t in ('seguridad','peligro','riesgo')):score-=15
  if p['pdf_page'] in (6,7):score-=20
  hits.append((score,p))
 if not hits:return jsonify(status='unverified',answer='No he encontrado una sección suficientemente relevante para confirmar la respuesta.',source=None)
 hits.sort(key=lambda x:-x[0]);score,p=hits[0]
 if score<10:return jsonify(status='unverified',answer='No hay evidencia suficiente en el índice para responder con seguridad.',source=None)
 return jsonify(status='partial',answer='He localizado una página relacionada, pero el valor o procedimiento requiere comprobación en el manual original.',source={'manual':MANUAL,'page':p.get('printed_page'),'pdf_page':p['pdf_page'],'verification':'localización; contenido no validado'},next_step='Comprueba la página indicada en el PDF o contacta con soporte técnico.')

@app.after_request
def headers(response):
 response.headers['Cache-Control']='no-store'
 response.headers['X-Content-Type-Options']='nosniff'
 response.headers['Referrer-Policy']='no-referrer'
 return response
