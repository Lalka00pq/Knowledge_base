def main() -> None:
    import uvicorn

    uvicorn.run("knowledge_base.main:app", host="127.0.0.1", port=8000)
