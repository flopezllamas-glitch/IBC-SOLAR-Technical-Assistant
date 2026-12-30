# IBC SOLAR Technical Assistant - Render backend starter

Servidor Python de arranque seguro. **No consulta aún PDF, SharePoint ni IA** y nunca inventa respuestas técnicas.

## Subir a GitHub
Subir `app.py`, `requirements.txt` y `render.yaml` a la **raíz** del repositorio, junto a `index.html` si existe. No subir manuales internos, claves ni `.env`.

## Configurar Render (Web Service existente)
- Language/Runtime: Python
- Root directory: vacío (raíz del repositorio)
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn --bind 0.0.0.0:$PORT app:app`
- Instance: Free (solo pruebas)
- Manual Deploy > Deploy latest commit

Alternativa: crear un Blueprint usando `render.yaml` (no hace falta si ya existe Web Service).

## Probar
- `https://TU-SERVICIO.onrender.com/health` devuelve `{"status":"ok"}`.
- `POST /api/ask` JSON: `{"product":"Inversor","manufacturer":"Huawei","model":"SUN2000-5K-LB0","question":"¿Qué significa el error 123?"}`.
- Devuelve `not_connected` deliberadamente hasta configurar un backend de consulta documental y el proveedor de IA.

**La interfaz GitHub Pages no queda conectada automáticamente**. Después habrá que definir endpoint público, CORS restringido al dominio de GitHub Pages, límites de uso, autenticación de servidor, documentos aprobados y OCR seguro.
