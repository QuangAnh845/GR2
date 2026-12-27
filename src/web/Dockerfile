FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY src/web/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY docs/api_schema.md docs/
COPY src/reports/__init__.py src/reports/contract.py src/reports/
COPY src/web src/web
USER 10001
CMD ["uvicorn", "src.web.main:app", "--host", "0.0.0.0", "--port", "8000"]
