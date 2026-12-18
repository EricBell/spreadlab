from fastapi import FastAPI

app = FastAPI(title="SpreadLab")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
