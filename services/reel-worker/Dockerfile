# Renom's video worker: pause trimming, word-by-word captions, motion graphics
# (vendor/motion-graphics) and effects (vendor/reel-effects) behind a small job API. Build from the repo root:
#   docker build -f services/reel-worker/Dockerfile -t renom-reel-worker .
# On Railway: a separate service from this repo, Root Directory "/",
# RAILWAY_DOCKERFILE_PATH=services/reel-worker/Dockerfile (see README).
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/models/hf WHISPER_MODEL=small \
    REEL_EFFECTS_DIR=/app/vendor/reel-effects MOGRAPH_DIR=/app/vendor/motion-graphics DATA_DIR=/data/jobs \
    OMP_NUM_THREADS=2

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg libgl1 libegl1 libgles2 libglib2.0-0 libxcb1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY services/reel-worker/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Models at build time, so the first job doesn't wait on a download.
# YuNet (face) and the selfie segmenter ship with reel-effects; whisper is fetched here.
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('${WHISPER_MODEL}', device='cpu', compute_type='int8')"
# From here on, never reach out to the model hub: the model is baked in.
ENV HF_HUB_OFFLINE=1

COPY vendor/reel-effects ./vendor/reel-effects
COPY vendor/motion-graphics ./vendor/motion-graphics
COPY services/reel-worker/pipeline.py services/reel-worker/planner.py services/reel-worker/server.py services/reel-worker/mograph_engine.py ./
# Motion Pack (off unless MOTION_PACK_ENABLED is set): headless Chromium renders its graphics.
# The browser lives outside /root so the non-root worker user can run it.
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers
RUN pip install --no-cache-dir playwright==1.63.0 \
 && python -m playwright install --with-deps --only-shell chromium \
 && rm -rf /var/lib/apt/lists/*
COPY services/reel-worker/motion_pack ./motion_pack
# Fail the build if the face models or either engine doesn't load.
RUN python -c "import cv2, mediapipe, PIL, numpy, faster_whisper; from ai_edge_litert.interpreter import Interpreter; import os; assert os.path.exists('vendor/reel-effects/models/yunet.onnx')" \
 && (cd vendor/reel-effects/scripts && python fx.py --list > /dev/null) \
 && (cd vendor/motion-graphics/scripts && python -c "import mograph, mg_core; assert len(mg_core.STYLES) >= 7") \
 && python -c "import mograph_engine; assert mograph_engine.available(); mograph_engine.system_prompt()" \
 && python -c "from playwright.sync_api import sync_playwright; p = sync_playwright().start(); b = p.chromium.launch(); b.close(); p.stop()" \
 && python -c "import motion_pack; assert len(motion_pack.T.TEMPLATES) == 12"

RUN useradd -m worker && mkdir -p /data/jobs && chown -R worker /data /app /models
USER worker
EXPOSE 8080
CMD ["python", "server.py"]
