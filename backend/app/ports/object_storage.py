"""Object storage port — production S3-compatible adapter TBD.

T8.1 MVP uses process-local ``InMemoryObjectStore`` in ``app.core.data_rights``
(bytes + checksum + object_key). Do not treat that as production storage.
"""
