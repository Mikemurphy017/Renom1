# Renom's video worker: every take is edited by the motion-graphics skill
# (vendor/motion-graphics), with the reel-effects recipe (vendor/reel-effects)
# as the fallback, behind a small job API. Build from the repo root:
#   docker build -f services/reel-worker/Dockerfile -t renom-reel-worker .
# On Railway: a separate service from this repo, Root Directory "/",
# RAILWAY_DOCKERFILE_PATH=services/reel-worker/Dockerfile (see README).
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/models/hf WHISPER_MODEL=small \
    REEL_EFFECTS_DIR=/app/vendor/reel-effects MOTION_GRAPHICS_DIR=/app/vendor/motion-graphics DATA_DIR=/data/jobs \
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
COPY services/reel-worker/pipeline.py services/reel-worker/planner.py services/reel-worker/director.py services/reel-worker/server.py ./
# Fail the build if the face models or the effects engine don't load.
RUN python -c "import cv2, mediapipe, PIL, numpy, faster_whisper; import os; assert os.path.exists('vendor/reel-effects/models/yunet.onnx')" \
 && (cd vendor/reel-effects/scripts && python fx.py --list > /dev/null) \
 && (cd vendor/motion-graphics/scripts && python mograph.py --help > /dev/null && python -c "import mg_core, mg_components, mg_editorial; from ai_edge_litert.interpreter import Interpreter")

RUN useradd -m worker && mkdir -p /data/jobs && chown -R worker /data /app /models
USER worker
EXPOSE 8080
CMD ["python", "server.py"]
