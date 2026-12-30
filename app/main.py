from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from app.api.refund_routes import router
from app.services.logging_config import configure_logging

configure_logging()

app = FastAPI(
    title="AI Agent Reliability Demo",
    description=(
        "Demonstrating AI agent tool execution "
        "failure and result verification."
    ),
    version="1.0.0"
)

app.include_router(router)


@app.get("/")
def health_check():
    return {
        "status": "running",
        "message": "AI Agent Reliability Demo is ready"
    }


@app.get("/demo", include_in_schema=False)
def demo_page():
    demo_file = Path(__file__).parent / "demo.html"
    return FileResponse(demo_file)
