FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 TOSCO_DATA=/data
WORKDIR /app
COPY pyproject.toml README.md ./
COPY tosco_drops ./tosco_drops
RUN pip install --no-cache-dir . && useradd -m app && mkdir /data && chown app /data
USER app
VOLUME /data
EXPOSE 8787
# Em Docker o painel precisa escutar em 0.0.0.0 => defina "password" em /data/settings.json
CMD ["tosco-drops", "--host", "0.0.0.0", "--no-browser"]
