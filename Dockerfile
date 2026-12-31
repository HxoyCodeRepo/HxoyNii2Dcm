FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml LICENSE README.md ./
COPY hxoy_nii2dcm ./hxoy_nii2dcm

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir . && \
    HxoyNii2Dcm -h && \
    HxoyNii2Dcm -v

ENTRYPOINT ["HxoyNii2Dcm"]
