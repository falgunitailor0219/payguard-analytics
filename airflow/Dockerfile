FROM apache/airflow:2.10.5-python3.12
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
 && rm -rf /var/lib/apt/lists/*
USER airflow
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY --chown=airflow:root . /opt/payguard
ENV PYTHONPATH=/opt/payguard/src:/opt/payguard
