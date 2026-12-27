FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "cryptography>=42"
COPY run.py ./
COPY malfa_hr ./malfa_hr
COPY static ./static
COPY bridge ./bridge
ENV MALFA_DATA_DIR=/data MALFA_HOST=0.0.0.0 MALFA_PORT=8000 MALFA_ADMS_PORT=8081 MALFA_QUIET=1 MALFA_TRUST_PROXY=1
RUN useradd --system --uid 10001 malfa && mkdir -p /data && chown malfa /data
USER malfa
VOLUME ["/data"]
EXPOSE 8000 8081
CMD ["python3", "run.py"]
