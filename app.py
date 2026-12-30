import os,re,time,unicodedata,json
from flask import Flask,jsonify,request
from flask_cors import CORS
import boto3
from botocore.config import Config
app=Flask(__name__)
CORS(app,resources={r'/api/ask':{'origins':['https://flopezllamas-glitch.github.io']}})
MODELS=['SUN2000-3K-LB0','SUN2000-3.68K-LB0','SUN2000-4K-LB0','SUN2000-4.6K-LB0','SUN2000-5K-LB0','SUN2000-6K-LB0']
MANUAL='Serie SUN2000-(3K-6K)-LB0 Manual del usuario, ed. 07 (30/06/2026)'
CACHE={'data':None,'until':0}
STOP={'cual','como','donde','para','sobre','tiene','esta','este','son','del','los','las','una','uno','que','con','por','modelo','sun2000','huawei','inversor','cuanto','cuantos','puede','debe','hacer','hay','indica'}
def norm(s):
 s=unicodedata.normalize('NFKD',str(s).lower());return ''.join(c for c in s if not unicodedata.combining(c))
def tokens(s):return {x for x in re.findall(r'[a-z0-9]{3,}',norm(s)) if x not in STOP}
def index():
 if CACHE['data'] and time.time()<CACHE['until']:return CACHE['data']
 s3=boto3.client('s3',endpoint_url=os.environ['B2_ENDPOINT'],aws_access_key_id=os.environ['B2_KEY_ID'],aws_secret_access_key=os.environ['B2_APPLICATION_KEY'],config=Config(signature_version='s3v4',connect_timeout=5,read_timeout=12,retries={'max_attempts':2}))
 obj=s3.get_object(Bucket=os.environ.get('B2_BUCKET_NAME','ibc-solar-manuales-privado'),Key='indice_huawei_v5_privado.json')
 if obj['ContentLength']>3000000:raise ValueError('Index too large')
 data=json.loads(obj['Body'].read(3000001))
 if data.get('schema')!=1 or len(data.get('pages',[]))!=121:raise ValueError('Invalid index')
 CACHE.update(data=data,until=time.time()+300)
 return data
@app.get('/')
def home():return jsonify(status='online',mode='v5_busqueda_paginas',storage='Backblaze B2')
@app.get('/health')
def health():return jsonify(status='ok',version='5')
@app.post('/api/ask')
def ask():
 d=request.get_json(silent=True) or {}
 if not isinstance(d,dict) or any(not isinstance(d.get(k),str) or not d[k].strip() for k in ('product','manufacturer','model','question')):return jsonify(error='Faltan campos obligatorios'),400
 model=d['model'].strip().upper();q=d['question'].strip()
 if len(q)>350:return jsonify(error='Consulta demasiado larga'),400
 if model not in MODELS or norm(d['manufacturer'])!='huawei' or norm(d['product']) not in ('inversor','inverter'):return jsonify(status='unverified',answer='No existe documentación aprobada para el modelo seleccionado.',source=None)
 # Exact model-column facts, manually checked against PDF original.
 if 'potencia' in norm(q) and any(t in norm(q) for t in ('nominal','salida')) and not any(t in norm(q) for t in ('entrada','aparente','activa maxima','isla')):
  values=dict(zip(MODELS,['3000 W','3680 W','4000 W','4600 W','5000 W','6000 W']))
  return jsonify(status='documented',answer=f'{model}: potencia de salida nominal = {values[model]}.',source={'manual':MANUAL,'page':89,'pdf_page':96,'section':'9 Especificaciones técnicas'})
 try:data=index()
 except Exception:
  app.logger.exception('V5 private index unavailable')
  return jsonify(status='unavailable',answer='No está disponible el índice privado V5. Comprueba que se haya subido a Backblaze.',source=None),503
 ts=tokens(q)
 if not ts:return jsonify(status='unverified',answer='Especifica el dato técnico que necesitas consultar.',source=None)
 ranked=[]
 for page in data['pages']:
  number=page['pdf_page']
  if number<8:continue
  text=page['text']
  # rank short blocks, not entire pages
  blocks=re.split(r'\n\s*\n',text)
  if len(blocks)<2:blocks=[text[i:i+750] for i in range(0,len(text),600)]
  for block in blocks:
   words=tokens(block)
   hits=len(ts & words)
   if hits<max(1,min(2,len(ts))):continue
   # shared-model tables cannot be safely interpreted as model-specific values
   multi=bool(re.search(r'SUN2000\s*[-–]?\s*(?:3K|4K|5K|6K)',block,re.I)) and len(re.findall(r'SUN2000\s*[-–]?\s*(?:3K|4K|5K|6K)',block,re.I))>1
   score=hits*5+sum(1 for w in ts if w in norm(block)) - (6 if multi else 0)
   ranked.append((score,page,block,multi))
 if not ranked:return jsonify(status='unverified',answer='No se ha localizado una sección suficientemente relacionada en el manual. No puedo confirmar la respuesta.',source=None)
 ranked.sort(key=lambda x:-x[0]);score,page,block,multi=ranked[0]
 # Only show brief search location, not fabricated technical answer or lengthy copyrighted passage.
 heading=' '.join(block.split())[:170]
 return jsonify(status='partial',answer=('He localizado una sección relacionada en el manual, pero no puedo confirmar automáticamente una especificación para este modelo.' if multi else 'He localizado información relacionada. Comprueba la sección indicada antes de aplicar el dato técnico.'),documented_information=heading,source={'manual':MANUAL,'page':page['printed_page'],'pdf_page':page['pdf_page'],'verification':'localización documental; valor no validado'},next_step='Para una respuesta técnica exacta, verifica el dato en el PDF original o contacta con soporte técnico.')
