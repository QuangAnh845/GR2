ARG AIRFLOW_VERSION=2.10.5
FROM apache/airflow:${AIRFLOW_VERSION}-python3.10

ARG AIRFLOW_VERSION=2.10.5
ARG SPARK_VERSION=3.5.9
ARG ICEBERG_VERSION=1.12.0
ARG POSTGRES_JDBC_VERSION=42.7.14
ARG SPARK_PROVIDER_VERSION=4.11.3

USER root

RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates curl openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/spark/conf /opt/spark/jars /opt/spark/jobs /opt/spark/events \
    && curl --fail --location --retry 3 \
      --output /opt/spark/jars/iceberg-spark-runtime.jar \
      "https://repo1.maven.org/maven2/org/apache/iceberg/iceberg-spark-runtime-3.5_2.12/${ICEBERG_VERSION}/iceberg-spark-runtime-3.5_2.12-${ICEBERG_VERSION}.jar" \
    && curl --fail --location --retry 3 \
      --output /opt/spark/jars/iceberg-aws-bundle.jar \
      "https://repo1.maven.org/maven2/org/apache/iceberg/iceberg-aws-bundle/${ICEBERG_VERSION}/iceberg-aws-bundle-${ICEBERG_VERSION}.jar" \
    && curl --fail --location --retry 3 \
      --output /opt/spark/jars/postgresql.jar \
      "https://repo1.maven.org/maven2/org/postgresql/postgresql/${POSTGRES_JDBC_VERSION}/postgresql-${POSTGRES_JDBC_VERSION}.jar" \
    && chown -R airflow:root /opt/spark

USER airflow

RUN pip install --no-cache-dir \
      "apache-airflow==${AIRFLOW_VERSION}" \
      "apache-airflow-providers-apache-spark==${SPARK_PROVIDER_VERSION}" \
      "pyspark==${SPARK_VERSION}"

ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
ENV PATH="/home/airflow/.local/bin:${PATH}"

# The Airflow client driver needs the same S3A connector as the Spark worker.
RUN jars="$(python -c 'import pathlib,pyspark; print(pathlib.Path(pyspark.__file__).parent / "jars")')" \
    && curl -fsSL --retry 3 -o "$jars/hadoop-aws.jar" \
      https://repo.maven.apache.org/maven2/org/apache/hadoop/hadoop-aws/3.3.4/hadoop-aws-3.3.4.jar \
    && curl -fsSL --retry 3 -o "$jars/aws-java-sdk-bundle.jar" \
      https://repo.maven.apache.org/maven2/com/amazonaws/aws-java-sdk-bundle/1.12.262/aws-java-sdk-bundle-1.12.262.jar
