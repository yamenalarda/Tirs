from fastapi import FastAPI

app = FastAPI(
    title="Tirs API",
    description="Development foundation for the Tirs scholarly platform.",
    version="0.1.0",
)


@app.get("/", tags=["status"])
def root() -> dict[str, str]:
    return {"name": "Tirs API", "status": "development shell"}


@app.get("/health", tags=["status"])
def health() -> dict[str, str]:
    return {"status": "ok"}
