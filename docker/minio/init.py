import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


BUCKETS = ("raw", "warehouse", "serving")


def main() -> None:
    client = boto3.client(
        "s3",
        endpoint_url="http://minio:9000",
        aws_access_key_id=os.environ["MINIO_ROOT_USER"],
        aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"],
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )

    for bucket in BUCKETS:
        try:
            client.head_bucket(Bucket=bucket)
            print(f"Bucket already exists: {bucket}")
        except ClientError as error:
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if status != 404:
                raise
            client.create_bucket(Bucket=bucket)
            print(f"Created bucket: {bucket}")

    names = sorted(item["Name"] for item in client.list_buckets()["Buckets"])
    print(f"Buckets ready: {', '.join(names)}")


if __name__ == "__main__":
    main()
