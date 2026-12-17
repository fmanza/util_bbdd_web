# docs

Documentación funcional o técnica de lo ya implementado, sin inventar capacidades.

## Contexto obligatorio

Lee y aplica, en este orden:
1. `.github/prompts/documentation.prompt.md` — inputs, contrato de salida y reglas (manda sobre este fichero)
2. Agentes: Documentation Generator → Version Closer (`.github/agents/`)

## Reglas de ejecución

- Si falta algún input del prompt, DETENTE y aclara antes de emitir PLAN.
- En flujos con IMPLEMENT, detente tras AUDIT_PLAN y espera aprobación explícita.

## Ejemplo de entrada

```text
/docs

Objetivo: guía de uso de la carga bulk
Tipo: guía de uso + ayuda de la aplicación
Alcance: docs/guides/, docs/help/{es,en}/
```
