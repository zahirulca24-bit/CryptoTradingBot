from fastapi import FastAPI, Response

app = FastAPI(title="CryptoTradingBot")


@app.get("/")
def root():
    return {"status": "ok", "service": "CryptoTradingBot"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)
