"""Shared constants for the Redis Stream that carries span batches from the
ingest endpoint to the span-writer worker. Centralised so producer (api/ingest.py)
and consumer (workers/span_writer.py) can't drift apart on the name.
"""

SPANS_STREAM = "caliper:spans"
SPANS_CONSUMER_GROUP = "span-writers"
SPANS_STREAM_MAXLEN = 1_000_000

MAX_SPAN_PAYLOAD_BYTES = 64 * 1024
