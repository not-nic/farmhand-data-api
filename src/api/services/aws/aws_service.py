"""
Python module containing an AWS service to interact with AWS managed services through
boto3, primarily S3 / MinIO buckets.
"""
import io
from collections.abc import Iterator
from io import BytesIO
from os import PathLike
from pathlib import Path
from typing import Literal

import boto3
from boto3.s3.transfer import TransferConfig
from botocore.exceptions import ClientError
from mypy_boto3_s3 import ListObjectsV2Paginator
from mypy_boto3_s3.client import S3Client
from mypy_boto3_s3.type_defs import ObjectIdentifierTypeDef

from src.api.adapters import IteratorAsFileObj
from src.api.core.config import settings
from src.api.core.logger import logger
from src.api.utils import bucket_from_s3_uri, extension_to_content_type, key_from_s3_uri

TRANSFER_CONFIG = TransferConfig(
    multipart_threshold=64 * 1024 * 1024,
    multipart_chunksize=64 * 1024 * 1024,
    max_concurrency=8,
    use_threads=True,
)


class AwsService:
    """
    AWS service class used for uploading items into S3.
    """

    def __init__(self, bucket_name: str | None = None, endpoint_url: str | None = None):
        """
        Constructor for the AwsService
        :param bucket_name: (str) of the bucket to save content to.
        """
        self.bucket: str = bucket_name or settings.AWS_S3_INGEST_BUCKET_NAME
        self.endpoint_url = endpoint_url or settings.MINIO_ENDPOINT_URL

        self.s3: S3Client = boto3.client(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            endpoint_url=self.endpoint_url,
            region_name=settings.AWS_REGION,
        )

    def generate_pre_signed_url(
        self,
        object_key: str,
        method_type: Literal["get_object", "put_object"],
        expiration_time=300,
    ) -> str | None:
        """
        Generate a pre-signed URL to upload or view a mod in a farmhand bucket
        :param object_key: the object key to store the mod at.
        :param method_type: A literal of either "get_object" or "put_object".
        :param expiration_time: Pre-signed URL expiry time
        :return: (str) presigned URL location.
        """
        try:
            url = self.s3.generate_presigned_url(
                method_type,
                Params={"Bucket": self.bucket, "Key": object_key},
                ExpiresIn=expiration_time,
            )
            logger.debug("Generated pre-signed url for: %s", object_key)
        except ClientError as exc:
            logger.error("Failed to generate pre-signed url for '%s': %s", object_key, str(exc))
            raise

        return url

    def put_object(self, key: str, body: bytes, content_type: str | None = None) -> str:
        """
        Upload raw bytes to a specific key in the bucket.
        :param key: The full S3 object key, e.g. '123/assets/icon.png'.
        :param body: The raw bytes to upload.
        :param content_type: Optional MIME type for the object.
        :return: The S3 URI of the uploaded object.
        """
        extra_args = {"ContentType": content_type} if content_type else {}
        try:
            self.s3.put_object(Bucket=self.bucket, Key=key, Body=body, **extra_args)
            logger.debug("Put object '%s' to %s.", key, self.bucket)
            return f"s3://{self.bucket}/{key}"
        except ClientError as exc:
            logger.warning("Failed to put object '%s' to %s: %s", key, self.bucket, exc)
            raise

    def get_content_from_uri(self, uri: str) -> bytes:
        """
        Fetch the raw content of an S3 object directly from its S3 URI, using
        the bucket named in the URI.
        :param uri: The S3 URI e.g. 's3://farmhand-map-ingest/359448/FS25_Am_MLK/config/modDesc.xml'
        :return: Raw bytes of the object.
        """
        bucket = bucket_from_s3_uri(uri)
        key = key_from_s3_uri(uri)
        try:
            response = self.s3.get_object(Bucket=bucket, Key=key)
            return response["Body"].read()
        except self.s3.exceptions.NoSuchKey:
            logger.warning("No object found for '%s'.", uri)
            raise
        except ClientError as exc:
            logger.warning("Failed to get content for '%s': %s", uri, exc)
            raise

    def upload_object(self, file_obj: bytes, mod_id: int, file_name: str) -> str:
        """
        Method to upload a file object to a 'farmhand' bucket.
        :param file_obj: The bytes of the file object.
        :param mod_id: The 'id' of the mod from the ModHub.
        :param file_name: The filename of the object.
        :return: A S3 URI of the location.
        """
        object_key = f"{mod_id}/{file_name}"
        try:
            self.s3.upload_fileobj(
                BytesIO(file_obj),
                self.bucket,
                object_key,
                Config=TRANSFER_CONFIG
            )
            return f"s3://{self.bucket}/{object_key}"
        except ClientError as exc:
            logger.warning(
                "Failed to upload '%s' to %s. Reason: %s", object_key, self.bucket, str(exc)
            )
            raise

    def upload_directory_contents(self, files: list[Path], root_dir: Path, object_key: str) -> str:
        """
        Function to upload the contents of a directory to a bucket.
        :param files: The files to be uploaded.
        :param root_dir: The root directory of the zip file.
        :param object_key: The key of the object in S3.
        :return: A S3 URI of the uploaded directory.
        """
        for file_path in files:
            relative_path = file_path.relative_to(root_dir)
            key = f"{object_key}/{relative_path.as_posix()}"
            try:
                self.s3.upload_file(
                    str(file_path),
                    self.bucket,
                    key,
                    ExtraArgs={"ContentType": extension_to_content_type(relative_path.suffix)},
                    Config=TRANSFER_CONFIG
                )
                logger.debug("Uploading '%s' to %s ", key, self.bucket)
            except ClientError as exc:
                logger.warning("Failed to upload '%s' to %s: %s", key, self.bucket, str(exc))
                raise

        return f"s3://{self.bucket}/{object_key}"

    def upload_stream(self, stream: Iterator[bytes], mod_id: int, file_name: str) -> str:
        """
        Streams a file object directly to the Bucket.
        :param stream: An iterator of bytes chunks to stream to S3.
        :param mod_id: The 'id' of the mod from the ModHub.
        :param file_name: The filename of the object.
        :return: A S3 URI of the location.
        """
        object_key = f"{mod_id}/{file_name}"
        buffer_size = settings.STREAM_MULTIPART_CHUNK_SIZE_MB * 1024 * 1024

        try:
            self.s3.upload_fileobj(
                io.BufferedReader(IteratorAsFileObj(stream), buffer_size=buffer_size),
                self.bucket,
                object_key,
                Config=self._stream_transfer_config(),
            )
            return f"s3://{self.bucket}/{object_key}"
        except ClientError as exc:
            logger.warning(
                "Failed to upload '%s' to %s. Reason: %s", object_key, self.bucket, str(exc)
            )
            raise

    def download_object(self, key, download_location: PathLike | str) -> None:
        """
        Function to download an object from S3 and save it to a temporary file.
        :param key: The key of the S3 object is to download.
        :param download_location: The temp-file in which the object is saved.
        """
        try:
            self.s3.download_file(
                Bucket=self.bucket,
                Key=key,
                Filename=download_location,
                Config=TRANSFER_CONFIG
            )
        except ClientError as exc:
            logger.warning("Failed to download '%s' from %s: %s", key, self.bucket, str(exc))
            raise

    def delete_object(self, key: str) -> None:
        """
        Delete an object from a bucket.
        :param key: The key of the Object to delete
        """
        try:
            self.s3.delete_object(Bucket=self.bucket, Key=key)
            logger.debug("Deleted '%s' from %s.", key, self.bucket)
        except ClientError as exc:
            logger.warning("Failed to delete '%s' from %s: %s", key, self.bucket, exc)
            raise

    def list_objects(self, prefix: str) -> list[tuple[str, int]]:
        """
        List all objects under a prefix and return their keys and sizes in bytes.

        :param prefix: The S3 key prefix to list under (e.g. "359448/").
        :return: List of (key, size_in_bytes) tuples.
        """
        results: list[tuple[str, int]] = []

        try:
            paginator: ListObjectsV2Paginator = self.s3.get_paginator("list_objects_v2")

            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                for obj in page.get("Contents", []):
                    results.append((obj["Key"], obj["Size"]))

            return results
        except ClientError as exc:
            logger.warning("Failed to list prefix '%s' from %s: %s", prefix, self.bucket, exc)
            raise

    def get_object(self, key: str) -> bytes:
        """
        Fetch the raw content of an object by key.
        :param key: The S3 object key.
        :return: Raw bytes of the object.
        """
        return self.get_content_from_uri(self.build_uri(key))

    def get_latest_key(self, prefix: str, suffix: str = "") -> str | None:
        """
        Find the most recently modified object under a prefix.
        :param prefix: The S3 key prefix to search, e.g. "vehicle-bundles/".
        :param suffix: Only consider keys ending with this, e.g. ".zip".
        :return: The newest key, or None if there are no matching objects.
        """
        latest: tuple | None = None
        try:
            paginator: ListObjectsV2Paginator = self.s3.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                for obj in page.get("Contents", []):
                    if obj["Key"].endswith(suffix) and (
                        latest is None or obj["LastModified"] > latest[0]
                    ):
                        latest = (obj["LastModified"], obj["Key"])
        except ClientError as exc:
            logger.warning("Failed to list prefix '%s' from %s: %s", prefix, self.bucket, exc)
            raise
        return latest[1] if latest else None

    def get_object_size(self, key: str) -> int:
        """
        Return the size in bytes of an object in the bucket.
        :param key: The S3 object key.
        :return: Size in bytes.
        """
        try:
            response = self.s3.head_object(Bucket=self.bucket, Key=key)
            return response["ContentLength"]
        except ClientError as exc:
            logger.warning("Failed to get size for '%s': %s", key, exc)
            raise

    def delete_prefix(self, prefix: str) -> int:
        """
        Delete all objects under an S3 prefix.

        :param prefix: Prefix to delete (e.g. "123/map")
        :return: Number of deleted objects.
        """
        deleted: int = 0

        try:
            paginator: ListObjectsV2Paginator = self.s3.get_paginator("list_objects_v2")

            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                contents = page.get("Contents", [])
                if not contents:
                    continue

                objects: list[ObjectIdentifierTypeDef] = [{"Key": obj["Key"]} for obj in contents]
                self.s3.delete_objects(
                    Bucket=self.bucket,
                    Delete={"Objects": objects},
                )

                deleted += len(objects)
            logger.debug("Deleted %d object(s) under prefix '%s' from %s.", deleted, prefix, self.bucket)
            return deleted
        except ClientError as exc:
            logger.warning("Failed to delete prefix '%s' from %s: %s", prefix, self.bucket, exc)
            raise

    def build_uri(self, key: str) -> str:
        """
        Construct a S3 URI for an object.

        :param key: The S3 object key.
        :return: Full S3 URI, e.g. 's3://bucket/key'.
        """
        return f"s3://{self.bucket}/{key}"

    @staticmethod
    def _stream_transfer_config() -> TransferConfig:
        """
        Create a Stream TransferConfig for concurrent downloads.
        """
        chunk_size = settings.STREAM_MULTIPART_CHUNK_SIZE_MB * 1024 * 1024
        return TransferConfig(
            multipart_threshold=chunk_size,
            multipart_chunksize=chunk_size,
            max_concurrency=settings.STREAM_MAX_CONCURRENCY,
            use_threads=True,
        )
