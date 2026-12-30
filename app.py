import os, re, time, unicodedata
from flask import Flask, jsonify, request
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from flask_cors import CORS

app = Flask(__name__)
CORS(app, resources={r'/api/ask': {'origins': ['https://flopezllamas-glitch.github.io']}})
BUCKET = os.getenv('B2_BUCKET_NAME', 'ibc-solar-manuales-privado')
OBJECT = 'indice_word_local.json'
CACHE = {'until': 0, 'data': None}


def normalize(text):
    text = unicodedata.normalize('NFKD', str(text).lower())
    return ''.join(c for c in text if not unicodedata.combining(c))


def get_documents():
    if CACHE['data'] is not None and time.time() < CACHE['until']:
        return CACHE['data']
    required = ('B2_KEY_ID', 'B2_APPLICATION_KEY', 'B2_ENDPOINT')
    if not all(os.getenv(k) for k in required):
        raise RuntimeError('Configuracion privada incompleta')
    s3 = boto3.client('s3', endpoint_url=os.environ['B2_ENDPOINT'],
                      aws_access_key_id=os.environ['B2_KEY_ID'],
                      aws_secret_access_key=os.environ['B2_APPLICATION_KEY'],
                      config=Config(signature_version='s3v4', connect_timeout=5, read_timeout=10, retries={'max_attempts': 2}))
    response = s3.get_object(Bucket=BUCKET, Key=OBJECT)
    if response['ContentLength'] > 3_000_000:
        raise ValueError('Indice demasiado grande')
    import json
    data = json.loads(response['Body'].read(3_000_001))
    if not isinstance(data, list):
        raise ValueError('Formato de indice inesperado')
    CACHE.update(data=data, until=time.time() + 300)
    return data


@app.get('/')
def home():
    return jsonify(status='online', mode='busqueda_documental_sin_ia', storage='Backblaze B2', ready_for_queries=True)


@app.get('/health')
def health():
    return jsonify(status='ok')


@app.post('/api/ask')
def ask():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify(error='Solicitud no valida'), 400
    for field in ('product', 'manufacturer', 'model', 'question'):
        if not isinstance(payload.get(field), str) or not payload[field].strip():
            return jsonify(error='Faltan campos obligatorios'), 400
    question = payload['question'].strip()
    if not 3 <= len(question) <= 350:
        return jsonify(error='Consulta demasiado corta o larga'), 400
    if normalize(payload['manufacturer']) != 'huawei' or normalize(payload['product']) not in ('inversor', 'inverter'):
        return jsonify(status='unverified', answer='Solo se ha preparado documentación de inversores Huawei para esta prueba.', source=None)
    model = payload['model'].strip().upper()
    if not re.fullmatch(r'SUN2000-(3K|3\.68K|4K|4\.6K|5K|6K)-LB0', model):
        return jsonify(status='unverified', answer='No hay documentación validada para ese modelo.', source=None)
    try:
        docs = get_documents()
    except (BotoCoreError, ClientError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        app.logger.warning('Document storage unavailable: %s', type(exc).__name__)
        return jsonify(status='unavailable', answer='El índice privado no está disponible. Contacta con soporte técnico.', source=None), 503
    terms = [t for t in re.findall(r'[a-z0-9]{4,}', normalize(question)) if t not in {'para','como','cual','tiene','sobre','esta','este','quiero','puedo','inversor','huawei','sun2000','modelo'}]
    if not terms:
        return jsonify(status='unverified', answer='Especifica el dato técnico que necesitas consultar.', source=None)
    # V3: avoid cross-model claims from Word-converted tables.
    # A paragraph mentioning several models is NEVER acceptable evidence.
    # Page references are not recoverable reliably from this Word index.
    all_models = re.compile(r'SUN2000\s*[-–]?\s*(?:3\.68K|4\.6K|3K|4K|5K|6K)\s*[-–]?\s*LB0', re.I)
    short_models = re.compile(r'(?<![A-Za-z0-9])(?:3\.68K|4\.6K|3K|4K|5K|6K)\s*[:：]', re.I)
    selected_short = model.split('-')[1]
    matches = []
    rejected_ambiguous = False
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        name = str(doc.get('archivo', ''))
        if 'sun2000' not in normalize(name) or 'lb0' not in normalize(name):
            continue
        text = str(doc.get('texto', ''))
        for paragraph in re.split(r'[\r\n]+', text):
            para = ' '.join(paragraph.split())
            if not 25 <= len(para) <= 700:
                continue
            # Word OCR/conversion artifacts are stripped for display, not interpreted.
            clean = re.sub(r'[\u25a0-\u25ff\ufffd\u0000-\u001f]', ' ', para)
            clean = ' '.join(clean.split())
            norm = normalize(clean)
            score = sum(1 for term in set(terms) if term in norm)
            if score < min(2, len(set(terms))):
                continue
            mentioned = {m.group(0).upper().replace(' ', '').replace('–', '-') for m in all_models.finditer(clean)}
            short = {m.group(0).split(':')[0].strip().upper() for m in short_models.finditer(clean)}
            # No selected-model isolation in a shared table row or model-free paragraph.
            if len(mentioned) > 1 or len(short) > 1 or (mentioned and model not in mentioned) or (short and selected_short not in short):
                rejected_ambiguous = True
                continue
            if model not in mentioned and selected_short not in short:
                continue
            # Never present a broken row with unreadable glyphs as evidence.
            if len(clean) < len(para) * .9:
                rejected_ambiguous = True
                continue
            matches.append((score, name, clean))
    if not matches:
        reason = ('El índice contiene tablas o fragmentos que mezclan modelos y no permiten aislar '
                  'el dato del equipo seleccionado.' if rejected_ambiguous else
                  'No he encontrado una referencia inequívoca al modelo y dato consultados.')
        return jsonify(status='unverified', answer=reason + ' No puedo confirmar la especificación.',
                       source=None, next_step='Comprueba la tabla del modelo exacto en el PDF original o contacta con soporte técnico.')
    matches.sort(key=lambda m: (-m[0], len(m[2])))
    _, filename, excerpt = matches[0]
    return jsonify(status='partial',
                   answer='He encontrado un fragmento asociado al modelo seleccionado, pero la conversión con Word no permite verificar automáticamente el valor ni la página original.',
                   documented_information=excerpt[:220],
                   source={'manual': filename, 'page': None, 'verification': 'pendiente'},
                   next_step='Comprueba el dato y la página en el PDF original antes de utilizarlo técnicamente.')
