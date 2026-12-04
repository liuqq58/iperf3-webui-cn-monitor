FROM python:3.13-slim

# 发行版自带的 iperf3（如需指定版本，用 IPERF3_BIN 环境变量指向自备二进制，见 README）
RUN apt-get update \
    && apt-get install -y --no-install-recommends iperf3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py env.yaml ./
COPY templates/ templates/
COPY static/ static/

# Web 端口（host 网络模式下直接生效）
ENV PORT=5000
EXPOSE 5000

CMD ["python3", "app.py"]
