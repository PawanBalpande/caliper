# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "langchain-core>=0.3",
#     "openinference-instrumentation-langchain>=0.1",
#     "opentelemetry-sdk>=1.27",
#     "opentelemetry-exporter-otlp-proto-http>=1.27",
# ]
# ///
"""Phase 1b acceptance check (SPEC.md §14): "a LangChain app instrumented
only with LangChainInstrumentor() and an OTLP exporter produces correct
traces with zero custom code."

Standalone on purpose (PEP 723 inline deps — run directly via `uv run`,
no `--with` flags to remember). A real LangChain app + the OpenInference
auto-instrumentor are test/demo-only dependencies; the server itself only
needs opentelemetry-proto to parse the wire format, so these stay out of
api/pyproject.toml entirely.

Usage:
    uv run scripts/otlp_langchain_check.py --api-key <raw key>
"""

import argparse

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from openinference.instrumentation.langchain import LangChainInstrumentor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--api-key", required=True)
    args = parser.parse_args()

    provider = TracerProvider()
    exporter = OTLPSpanExporter(
        endpoint=f"{args.base_url}/v1/traces",
        headers={"X-API-Key": args.api_key},
    )
    # Simple (not batched) so force_flush isn't needed to see it land.
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    # Zero custom code beyond pointing the instrumentor at our provider —
    # this is the actual acceptance bar from SPEC.md.
    LangChainInstrumentor().instrument(tracer_provider=provider)

    llm = FakeListChatModel(responses=["Caliper is a self-hosted LLM eval platform."])
    prompt = ChatPromptTemplate.from_messages([("human", "{question}")])
    chain = prompt | llm | StrOutputParser()

    print("invoking a LangChain chain instrumented only with LangChainInstrumentor()...")
    result = chain.invoke({"question": "What is Caliper?"})
    print(f"chain result: {result!r}")

    provider.shutdown()
    print(f"exported via OTLP to {args.base_url}/v1/traces")


if __name__ == "__main__":
    main()
