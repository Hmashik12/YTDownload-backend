FROM python:3.12-slim
# Deno: yt-dlp-এর YouTube JS challenge solver-এর জন্য দরকার (না থাকলে উচ্চ quality-র format হারিয়ে যায়)
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .
CMD ["sh","-c","uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
