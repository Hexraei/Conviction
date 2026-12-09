FROM python:3.11-slim

WORKDIR /app
COPY . /app
ENV PYTHONUNBUFFERED=1 PORT=8000
EXPOSE 8000

# the desk runs on the standard library alone; no pip install step
CMD ["sh", "-c", "python3 -m research_desk serve --dataset ${SIGNAL_DESK_DATASET:-data/stub} --out outputs --host 0.0.0.0 --port ${PORT:-8000}"]
