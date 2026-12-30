import os
from flask import Flask, jsonify, request

app = Flask(__name__)

@app.get('/')
def home():
    return jsonify(service='IBC SOLAR Technical Assistant API', status='online', mode='demo', documentation_connected=False)

@app.get('/health')
def health():
    return jsonify(status='ok')

@app.post('/api/ask')
def ask():
    payload = request.get_json(silent=True) or {}
    required = ('product', 'manufacturer', 'model', 'question')
    missing = [k for k in required if not isinstance(payload.get(k), str) or not payload[k].strip()]
    if missing:
        return jsonify(error='Missing required fields', fields=missing), 400
    if len(payload['question'].strip()) < 3:
        return jsonify(error='Question must contain at least 3 characters'), 400
    return jsonify(status='not_connected', answer='La API está activa, pero todavía no tiene acceso autorizado a los manuales ni a un modelo de IA. No puedo confirmar una respuesta técnica.', documented_information=[], unverified=['Consulta técnica sin verificar'], source=None, next_step='Configurar un repositorio privado de manuales y un proveedor de IA desde el servidor.'), 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', '10000')))
