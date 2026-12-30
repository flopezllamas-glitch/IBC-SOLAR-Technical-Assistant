import os,re,time,unicodedata
from flask import Flask,jsonify,request
from flask_cors import CORS
app=Flask(__name__)
CORS(app,resources={r'/api/ask':{'origins':['https://flopezllamas-glitch.github.io']}})
MODELS=['SUN2000-3K-LB0','SUN2000-3.68K-LB0','SUN2000-4K-LB0','SUN2000-4.6K-LB0','SUN2000-5K-LB0','SUN2000-6K-LB0']
MANUAL='Huawei Serie SUN2000-(3K-6K)-LB0, Manual del usuario, edición 07 (30/06/2026)'
# Facts transcribed from the original PDF, verified by model/column and printed page.
SPECS={
 'potencia_salida_nominal':dict(zip(MODELS,['3000 W','3680 W','4000 W','4600 W','5000 W','6000 W'])),
 'potencia_activa_maxima':dict(zip(MODELS,['3300 W','3680 W','4400 W','5000 W','5500 W','6600 W'])),
 'corriente_salida_maxima':dict(zip(MODELS,['15.0 A','16.0 A','20.0 A','23.0 A','25.0 A','30.0 A'])),
 'potencia_entrada_cc_recomendada':dict(zip(MODELS,['4500 W','5520 W','6000 W','6900 W','7500 W','9000 W'])),
}
LABELS={'potencia_salida_nominal':('Potencia de salida nominal',89),'potencia_activa_maxima':('Potencia activa máxima (cosφ = 1)',89),'corriente_salida_maxima':('Corriente de salida máxima',89),'potencia_entrada_cc_recomendada':('Potencia de CC de entrada máxima recomendada',87)}
SHARED={'ip':('Grado de protección IP','IP66',93),'mppt':('Cantidad de circuitos MPPT','2',88),'tension_cc':('Voltaje máximo de entrada de CC','600 V',87)}
def norm(s):
 s=unicodedata.normalize('NFKD',str(s).lower());return ''.join(c for c in s if not unicodedata.combining(c))
def source(page):return {'manual':MANUAL,'page':page,'pdf_page':page+7,'section':'9 Especificaciones técnicas','verification':'tabla original'}
@app.get('/')
def home():return jsonify(status='online',mode='v4_datos_verificados_pdf',documentation_connected='fichas_estructuradas',source=MANUAL)
@app.get('/health')
def health():return jsonify(status='ok',version='4')
@app.post('/api/ask')
def ask():
 d=request.get_json(silent=True) or {}
 if not isinstance(d,dict):return jsonify(error='Solicitud no válida'),400
 for k in ('product','manufacturer','model','question'):
  if not isinstance(d.get(k),str) or not d[k].strip():return jsonify(error='Completa producto, fabricante, modelo y consulta'),400
 if len(d['question'])>350:return jsonify(error='Consulta demasiado larga'),400
 model=d['model'].strip().upper();q=norm(d['question'])
 if model not in MODELS or norm(d['manufacturer'])!='huawei' or norm(d['product']) not in ('inversor','inverter'):
  return jsonify(status='unverified',answer='No hay ficha aprobada para el fabricante o modelo seleccionado.',source=None)
 # Safety: never claim an alarm code is defined in the general user manual.
 if re.search(r'\b(error|alarma|alarm|codigo|fault)\b',q):
  return jsonify(status='partial',answer='Este manual remite a la «Referencia de alarmas del inversor». No puedo confirmar aquí el significado del código indicado.',source={'manual':MANUAL,'page':83,'pdf_page':90,'section':'8.3 Resolución de problemas'},unverified='Diagnóstico del código de error')
 if 'potencia' in q or 'power' in q or 'watt' in q:
  if ('entrada' in q or 'input' in q or 'fotovoltaica' in q) and ('maxima' in q or 'recomendada' in q):key='potencia_entrada_cc_recomendada'
  elif 'activa' in q and ('maxima' in q or 'max' in q):key='potencia_activa_maxima'
  elif any(t in q for t in ('aparente','modo isla','respaldo')):
   return jsonify(status='unverified',answer='La consulta requiere precisar el parámetro y las condiciones. No extrapolo desde la potencia nominal.',source=None)
  else:key='potencia_salida_nominal'
  label,page=LABELS[key];value=SPECS[key][model]
  return jsonify(status='documented',answer=f'{model}: {label.lower()} = {value}.',source=source(page),parameter=key,value=value)
 if ('corriente' in q or 'intensidad' in q or 'current' in q) and ('salida' in q or 'output' in q) and ('max' in q or 'maxima' in q):
  key='corriente_salida_maxima';label,page=LABELS[key];value=SPECS[key][model]
  return jsonify(status='documented',answer=f'{model}: {label.lower()} = {value}.',source=source(page),parameter=key,value=value)
 for key,terms in [('ip',('ip66','proteccion ip','grado ip')),('mppt',('mppt','seguidores')),('tension_cc',('tension maxima de entrada','voltaje maximo de entrada','max dc voltage'))]:
  if any(t in q for t in terms):
   label,value,page=SHARED[key]
   return jsonify(status='documented',answer=f'{model}: {label.lower()} = {value}.',source=source(page),parameter=key,value=value)
 return jsonify(status='unverified',answer='No encuentro una ficha verificada para esta pregunta. No puedo confirmar la respuesta con los datos estructurados disponibles.',source=None,next_step='Consulta el manual original o contacta con soporte técnico.')
