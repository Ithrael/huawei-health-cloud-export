ARG PYTHON_IMAGE=mirror.gcr.io/library/python@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY web/server.py web/service.py web/manage.py ./web/
COPY skill/scripts/health.py skill/scripts/export.py skill/scripts/dashboard_catalog.py ./skill/scripts/
COPY skill/references/*.json ./skill/references/

USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["python", "web/server.py", "--api-port", "8080", "--state-dir", "/data/private"]
