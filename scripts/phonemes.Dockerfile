# One-shot image that exports the wav2vec2 phoneme model to ONNX (pronunciation feedback).
# torch and transformers are only needed for this export, so they stay out of the backend.
# Versions are the ones the export was validated with.
FROM python:3.12-slim
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.15.0 \
 && pip install --no-cache-dir transformers==5.27.1 onnx==1.23.2
COPY export_phoneme_model.py /export_phoneme_model.py
# The 1.2 GB download goes to a cache inside the container, not to the models volume.
ENV HF_HOME=/tmp/hf
CMD ["python", "/export_phoneme_model.py"]
