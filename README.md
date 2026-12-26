# Image Moderation API

[![CI](https://github.com/ArbanArfan/Image-Moderation-FastAPI/actions/workflows/ci.yml/badge.svg)](https://github.com/ArbanArfan/Image-Moderation-FastAPI/actions/workflows/ci.yml)

A REST API that checks uploaded images before an app shows them to people. It handles access tokens, upload validation, usage tracking and scoring, and the scoring engine can be replaced without touching the rest.

**Stack:** Python 3.12, FastAPI, Pydantic, MongoDB (Motor), Pillow, NumPy, Docker Compose, pytest, GitHub Actions

![The web page after checking an image](docs/screenshot.png)

> **About the engine:** the included one is a demo. It measures colours, not meaning, so it can't make real safety decisions. Connect a trained model or a cloud vision API before using this with real users.

## How it works

```mermaid
flowchart LR
    client[Web page or your app] -->|image + bearer token| api[FastAPI]
    api --> auth[Token check]
    auth --> validate[Decode and validate image]
    validate --> engine[Moderation engine]
    engine --> result[Scores and verdict]
    auth <--> db[(MongoDB)]
    result -->|usage record| db
```

## Design decisions

- **Only token hashes are stored.** A new token is shown once. Someone who reads the database can't use what they find.
- **The file's bytes are checked, not its declared type.** A text file named `photo.png` is rejected, and so is a broken image or one with too many pixels.
- **Scoring runs outside the event loop.** Decoding an image uses the CPU, so it runs in a thread pool and other requests keep moving.
- **The engine is one small interface.** A new engine needs a name and a `score()` method.
- **Tests need no database.** The storage layer is passed into the app, so tests use an in-memory version.

## Run it

You need Docker.

```bash
git clone https://github.com/ArbanArfan/Image-Moderation-FastAPI.git
cd Image-Moderation-FastAPI
cp .env.example .env     # then set ADMIN_TOKEN to a long random value
docker compose up --build
```

- Web page: http://localhost:3000
- Interactive API docs: http://localhost:7000/docs

Check an image from the command line:

```bash
curl -H "Authorization: Bearer $TOKEN" -F "file=@photo.jpg" http://localhost:7000/moderate
```

```json
{
  "is_safe": true,
  "risk_score": 0.234,
  "categories": [
    { "name": "nudity", "score": 0.234, "flagged": false },
    { "name": "violence", "score": 0.0006, "flagged": false }
  ],
  "engine": "heuristic-demo",
  "image_sha256": "94c729a0…",
  "analyzed_at": "2026-12-26T20:24:02Z",
  "processing_time_ms": 45
}
```

## Endpoints

| Method | Path | Who | What it does |
|---|---|---|---|
| `POST` | `/moderate` | Any token | Checks an image |
| `GET` | `/usage` | Any token | Shows that token's own usage |
| `GET` | `/auth/me` | Any token | Shows which token is in use |
| `GET` `POST` | `/auth/tokens` | Admin | Lists or creates tokens |
| `DELETE` | `/auth/tokens/{id}` | Admin | Revokes a token |
| `GET` | `/usage/{id}` | Admin | Shows any token's usage |
| `GET` | `/health` | Public | Reports API and database health |

## Use your own engine

```python
class MyEngine:
    name = "my-model-v1"

    def score(self, image):  # a Pillow RGB image
        return {"nudity": 0.02, "weapons": 0.91}

app = create_app(engine=MyEngine())
```

The image is safe when every score is below `RISK_THRESHOLD`.

## Develop

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
ruff check . && ruff format --check .
```

## Next steps

- Connect a real image classification model
- Add rate limits per token
- Support checking images by URL

## Author

Arban Arfan, Software Engineer. [Portfolio](https://arbanarfan.com) and [LinkedIn](https://www.linkedin.com/in/arban-arfan)
