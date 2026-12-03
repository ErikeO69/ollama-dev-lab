# Ollama Dev Lab

Laboratorio local con interfaz web para trabajar con modelos de Ollama (por ejemplo Qwen y DeepSeek) y convertir una idea en un prompt tecnico para un agente de codigo.

## Caracteristicas

- Lanzador que comprueba Python, Ollama y modelos instalados.
- Interfaz web local en `http://127.0.0.1:8765`.
- Selector de modelo, temperatura, tokens y contexto.
- Modo "arquitecto de software": genera prompts tecnicos estructurados.
- Pruebas de backend y de interfaz incluidas.

## Requisitos

- Python 3.10 o superior (solo biblioteca estandar).
- [Ollama](https://ollama.com) instalado y con al menos un modelo (por ejemplo `qwen2.5-coder:3b`).

## Uso

```bash
python iniciar.py
```

La primera vez crea un `config.json` local. Para volver a configurar, borra ese archivo. El archivo esta en `.gitignore`.

## Pruebas

```bash
python correr_tests.py
```

Las pruebas de interfaz requieren `playwright` y su navegador Chromium (opcional).

## Privacidad

Todo corre en tu equipo. El unico servicio externo es Ollama en `127.0.0.1`. No se incluyen claves ni cuentas.

## Licencia

Propietaria. Consulta `LICENSE`.
