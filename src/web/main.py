"""Read-only API for the versioned serving contracts and dated HTML reports."""
import json
import os
from contextlib import asynccontextmanager, closing
from datetime import date
from pathlib import Path
from typing import Literal

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from jsonschema import ValidationError

from src.reports.contract import encode, get, validator


def connect():
    return boto3.client(
        "s3", endpoint_url=os.environ["MINIO_ENDPOINT"], region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}, connect_timeout=3, read_timeout=8,
                      retries={"total_max_attempts": 2}),
    )


def create_app(storage=None):
    @asynccontextmanager
    async def lifespan(app):
        validator()
        if storage is None:
            with closing(connect()) as client:
                app.state.storage = client
                yield
        else:
            app.state.storage = storage
            yield

    app = FastAPI(title="BitScope", lifespan=lifespan)

    @app.exception_handler(BotoCoreError)
    @app.exception_handler(ClientError)
    async def storage_failure(request, exc):
        return JSONResponse({"detail": "Không thể truy cập kho dữ liệu MinIO."}, status_code=503)

    def checked(name, data):
        contract = validator()
        schema = contract.schema["properties"].get(name) or contract.schema["$defs"][name]
        try:
            contract.evolve(schema=schema).validate(data)
            encode(data)
        except (ValidationError, ValueError) as error:
            raise HTTPException(502, f"Dữ liệu không đúng lược đồ: {name}") from error
        return data

    def read(key, limit=None):
        try:
            data = get(app.state.storage, key)
        except ClientError as error:
            if error.response["Error"]["Code"] not in {"NoSuchKey", "404"}:
                raise
            raise HTTPException(404, f"Chưa có tệp serving/{key}. Hãy chạy export_serving.") from error
        except (json.JSONDecodeError, UnicodeError) as error:
            raise HTTPException(502, f"JSON không hợp lệ: {key}") from error
        checked(key, data)
        return data[-limit:] if limit else data

    @app.get("/api/summary")
    def summary():
        return read("latest_summary.json")

    @app.get("/api/candles")
    def candles(interval: Literal["1h", "1d"] = "1h", limit: int = Query(200, ge=1, le=5000)):
        return read(f"candles_{interval}.json", limit)

    @app.get("/api/signals")
    def signals(limit: int = Query(200, ge=1, le=5000)):
        return read("signals.json", limit)

    @app.get("/api/backtest")
    def backtest():
        return read("backtest_latest.json")

    @app.get("/api/reports")
    def reports():
        pages = app.state.storage.get_paginator("list_objects_v2")
        result = []
        for page in pages.paginate(Bucket="serving", Prefix="reports/"):
            for item in page.get("Contents", []):
                key = item["Key"]
                try:
                    day = date.fromisoformat(key.removeprefix("reports/").removesuffix(".html"))
                except ValueError:
                    continue
                if key == f"reports/{day}.html":
                    result.append({"date": day.isoformat(), "url": "/" + key})
        return checked("reports", sorted(result, key=lambda r: r["date"], reverse=True))

    @app.get("/reports/{day}.html", response_class=HTMLResponse)
    def report(day: date):
        key = f"reports/{day}.html"
        try:
            with closing(app.state.storage.get_object(Bucket="serving", Key=key)["Body"]) as stream:
                return HTMLResponse(stream.read(), headers={
                    "Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:",
                    "X-Content-Type-Options": "nosniff",
                })
        except ClientError as error:
            if error.response["Error"]["Code"] not in {"NoSuchKey", "404"}:
                raise
            raise HTTPException(404, f"Chưa có báo cáo ngày {day}.") from error

    @app.get("/api/health")
    def health():
        app.state.storage.head_bucket(Bucket="serving")
        return checked("health", {"status": "ok", "bucket": "serving"})

    app.mount("/", StaticFiles(directory=Path(__file__).with_name("static"), html=True))
    return app


app = create_app()
