# AUDIT_CODE — M4 tokens de API personales (2026-12-22)

Alcance: el de `SECURITY_REVIEW_M4.md`, con foco en corrección, contrato, textos y pruebas. Misma sesión que implementó:
no es independiente.

| # | Severidad | Hallazgo | Estado |
|---|---|---|---|
| F-1 | HIGH | `UploadGuard` llama a `csrf_protect` fuera de FastAPI: con el parámetro nuevo, toda subida habría dado 500. Lo detectaron mypy y la prueba que recorre la API | Corregido; `test_a_token_never_uploads` y `test_upload_guard.py` |
| F-2 | LOW | El permiso `tokens.use` formaba un grupo suelto en el formulario de roles | Corregido: grupo «Mi cuenta» |
| F-3 | LOW | La auditoría no podía filtrar las acciones `token.*` | Corregido: filtro «Tokens de API» |
| F-4 | INFO | Los ámbitos salen como `runs:read` en los errores de la API y con nombre en la pantalla | Correcto: quien lee el error es un programa |

Textos: los de `tokens.*` existen en los dos idiomas; las acciones nuevas de auditoría las vigila `auditActions.test.ts`.

**Veredicto:** `APROBADO`.
