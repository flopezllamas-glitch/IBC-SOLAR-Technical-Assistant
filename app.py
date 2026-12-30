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
    # Word extraction does not preserve reliable PDF page boundaries. Do not invent page citations.
    matches = []
    for doc in docs:
        if not isinstance(doc, dict):
            continue
        name = str(doc.get('archivo', ''))
        if 'sun2000' not in normalize(name) or 'lb0' not in normalize(name):
            continue
        text = str(doc.get('texto', ''))
        # Segment Word text into paragraphs. No long verbatim passages returned.
        for paragraph in re.split(r'[\r\n]+', text):
            para = ' '.join(paragraph.split())
            if not 35 <= len(para) <= 550:
                continue
            norm = normalize(para)
            score = sum(1 for term in set(terms) if term in norm)
            if score >= min(2, len(set(terms))):
                matches.append((score, name, para))
    if not matches:
        return jsonify(status='unverified', answer='No encuentro una coincidencia suficientemente clara en el índice. No puedo confirmar una respuesta con este manual.', source=None)
    matches.sort(key=lambda m: (-m[0], len(m[2])))
    # Search evidence only; Word conversion may scramble technical tables, so no inferred values.
    _, filename, excerpt = matches[0]
    return jsonify(status='partial', answer='He localizado información relacionada, pero no puedo verificar automáticamente la respuesta exacta ni la página original.',
                   documented_information=excerpt[:220], unverified='Interpretación técnica y número de página pendiente de validación',
                   source={'manual': filename, 'page': None, 'verification': 'pendiente'},
                   next_step='Verifica el dato en el PDF original o contacta con soporte técnico.')
