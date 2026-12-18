# chordchart web page as a hosted service (Google Cloud Run via deploy-cloudrun.ps1, or any Docker host).
#   docker build -t chordchart .
#   docker run --rm -p 7860:7860 chordchart      then open http://127.0.0.1:7860/
# Runs python -m chordlib.web --public (see "Hosting the web page" in README.md).
FROM python:3.11-slim

# ffmpeg reads m4a/webm/opus uploads.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

# CPU-only PyTorch first (much smaller than the default CUDA build), then the rest.
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
 && pip install --no-cache-dir -r /tmp/requirements.txt

# Run as an ordinary user, not root (uid 1000 also suits Hugging Face Spaces).
RUN useradd --create-home --uid 1000 app
WORKDIR /home/app/chordchart
COPY --chown=app:app chordchart.py ./
COPY --chown=app:app chordlib ./chordlib
USER app

# librosa's numba needs a writable cache folder.
ENV NUMBA_CACHE_DIR=/tmp/numba-cache \
    PYTHONUNBUFFERED=1 \
    PORT=7860
EXPOSE 7860

# --host 0.0.0.0 so the hosting service can reach it; PORT is set by most hosts.
CMD ["sh", "-c", "exec python -m chordlib.web --public --host 0.0.0.0 --port ${PORT} --max-mb ${MAX_MB:-50} --max-jobs ${MAX_JOBS:-1}"]
