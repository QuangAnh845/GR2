ARG SPARK_VERSION=3.5.9
FROM spark:${SPARK_VERSION}-scala2.12-java17-python3-ubuntu

ARG ICEBERG_VERSION=1.12.0
ARG POSTGRES_JDBC_VERSION=42.7.14

USER root

RUN apt-get update \
    && apt-get install --yes --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && curl --fail --location --retry 3 \
      --output /opt/spark/jars/iceberg-spark-runtime.jar \
      "https://repo1.maven.org/maven2/org/apache/iceberg/iceberg-spark-runtime-3.5_2.12/${ICEBERG_VERSION}/iceberg-spark-runtime-3.5_2.12-${ICEBERG_VERSION}.jar" \
    && curl --fail --location --retry 3 \
      --output /opt/spark/jars/iceberg-aws-bundle.jar \
      "https://repo1.maven.org/maven2/org/apache/iceberg/iceberg-aws-bundle/${ICEBERG_VERSION}/iceberg-aws-bundle-${ICEBERG_VERSION}.jar" \
    && curl --fail --location --retry 3 \
      --output /opt/spark/jars/postgresql.jar \
      "https://repo1.maven.org/maven2/org/postgresql/postgresql/${POSTGRES_JDBC_VERSION}/postgresql-${POSTGRES_JDBC_VERSION}.jar" \
    && mkdir -p /opt/spark/events /opt/spark/jobs \
    && chown -R spark:spark /opt/spark/events /opt/spark/jobs

COPY --chown=spark:spark docker/spark/spark-defaults.conf /opt/spark/conf/spark-defaults.conf

# Spark 3.5.9 ships Hadoop 3.3.4. S3A reads raw Parquet outside Iceberg.
RUN curl -fsSL --retry 3 -o /opt/spark/jars/hadoop-aws.jar \
      https://repo.maven.apache.org/maven2/org/apache/hadoop/hadoop-aws/3.3.4/hadoop-aws-3.3.4.jar \
    && curl -fsSL --retry 3 -o /opt/spark/jars/aws-java-sdk-bundle.jar \
      https://repo.maven.apache.org/maven2/com/amazonaws/aws-java-sdk-bundle/1.12.262/aws-java-sdk-bundle-1.12.262.jar

# Match the reporting dependencies available in the Airflow driver.
COPY src/reports/requirements.txt /tmp/report-requirements.txt
RUN python3 -m pip install --no-cache-dir -r /tmp/report-requirements.txt

USER spark
