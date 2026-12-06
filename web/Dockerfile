ARG PYTHON_IMAGE=mirror.gcr.io/library/python@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db
ARG NODE_IMAGE=mirror.gcr.io/library/node@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb
FROM ${NODE_IMAGE} AS modules
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --omit=dev

FROM modules AS browser
ARG PLAYWRIGHT_CHROMIUM_DOWNLOAD_HOST
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
RUN npx playwright install chromium --only-shell

FROM ${PYTHON_IMAGE} AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
WORKDIR /app
COPY --from=modules /usr/local/bin/node /usr/local/bin/node
COPY --from=modules /app/web/node_modules ./web/node_modules
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
       fonts-wqy-zenhei libasound2 libatk-bridge2.0-0 libatk1.0-0 libatspi2.0-0 \
       libdbus-1-3 libexpat1 libfontconfig1 libgbm1 libglib2.0-0 libnss3 libx11-6 \
       libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 libxrandr2 \
    && rm -rf /var/lib/apt/lists/*

FROM runtime AS single-account-runtime
COPY --from=browser /opt/playwright /opt/playwright
COPY web/server.py web/service.py web/manage.py web/browser.cjs ./web/
COPY web/static/apidoc.* ./web/static/
COPY skill/scripts/health.py skill/scripts/export.py skill/scripts/dashboard_catalog.py skill/scripts/browser_step.js ./skill/scripts/
COPY skill/references/*.json ./skill/references/
RUN chmod 0755 skill/references && chmod 0644 skill/references/*.json

USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["python", "web/server.py"]
CMD ["--api-port", "8080", "--state-dir", "/data/private"]

FROM single-account-runtime AS multi-user
USER root
COPY web/requirements-public.txt ./web/
RUN python -m pip install --no-cache-dir --only-binary=:all: -r web/requirements-public.txt
COPY web/accounts.py web/store.py web/public.py web/schema.sql ./web/
COPY web/static/public.* web/static/app.css ./web/static/
USER 10001:10001
ENTRYPOINT ["python", "web/public.py"]
CMD ["--bind", "0.0.0.0", "--port", "8080"]

FROM single-account-runtime AS single-account
