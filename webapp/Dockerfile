FROM invoice-extractor:latest

WORKDIR /app

COPY requirements.api.txt .
RUN pip install --no-cache-dir -r requirements.api.txt

COPY api.py excel_export.py ./

EXPOSE 8000

ENTRYPOINT []

CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]