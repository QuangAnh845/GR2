.PHONY: up down logs spark-shell create-tables clean

up:
	docker compose up -d --build --wait

down:
	docker compose down --remove-orphans

logs:
	docker compose logs -f --tail=200

spark-shell:
	MSYS_NO_PATHCONV=1 docker compose exec spark-master /opt/spark/bin/pyspark \
		--master spark://spark-master:7077 \
		--conf spark.driver.host=spark-master \
		--conf spark.driver.bindAddress=0.0.0.0

create-tables:
	MSYS_NO_PATHCONV=1 docker compose exec -T spark-master /opt/spark/bin/spark-submit \
		--master spark://spark-master:7077 \
		--conf spark.driver.host=spark-master \
		--conf spark.driver.bindAddress=0.0.0.0 \
		/opt/spark/scripts/create_tables.py

clean:
	docker compose down --volumes --remove-orphans
