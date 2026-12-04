FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY engine/ engine/
COPY server.py .
ENV PORT=8000
EXPOSE 8000
# NTS_SERVICE_KEY(국세청 사업자 상태조회 서비스키)는 배포 환경변수로만 넣는다. 이미지·코드에 넣지 않는다.
CMD ["python", "server.py"]
