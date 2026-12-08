FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt /tmp/reactor-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/reactor-requirements.txt

CMD ["python", "main.py"]
