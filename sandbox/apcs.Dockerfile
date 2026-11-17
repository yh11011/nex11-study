# Build offline from the locally verified Python image; pin the resulting image ID.
ARG BASE=study-ctf-tools:1
FROM ${BASE}
LABEL study.apcs.runtime="python3.12"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /tmp
USER 65534:65534
CMD ["python3", "-I"]
