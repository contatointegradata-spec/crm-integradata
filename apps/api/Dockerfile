# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Bibliotecas de sistema do WeasyPrint (PDF dos contratos): pango/harfbuzz e fontes.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libharfbuzz-subset0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

# 1) Só as dependências primeiro (camada em cache enquanto o pyproject não mudar).
#    O último comando gera um PDF de teste: o build falha se faltar biblioteca do WeasyPrint.
COPY pyproject.toml ./
RUN python -c "import tomllib; d = tomllib.load(open('pyproject.toml', 'rb'))['project']; \
open('/tmp/requirements.txt', 'w').write('\n'.join(d['dependencies'] + d['optional-dependencies']['sentry']))" \
 && pip install -r /tmp/requirements.txt \
 && python -c "import weasyprint; weasyprint.HTML(string='ok').write_pdf()"

# 2) Código da aplicação.
COPY . .
# /data/media: imagens enviadas pelo CRM (publicações e anúncios); /data/cnpj: base de CNPJ
# da busca de leads. Os dois são volumes no docker-compose.
RUN chmod +x docker-entrypoint.sh \
 && useradd --create-home --uid 1000 app \
 && mkdir -p /data/media /data/cnpj \
 && chown -R app:app /app /data/media /data/cnpj
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status == 200 else 1)"

ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
