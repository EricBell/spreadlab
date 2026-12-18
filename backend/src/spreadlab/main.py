from fastapi import FastAPI

from .api import router

app = FastAPI(title="SpreadLab")
app.include_router(router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
