"""Two opt-in tracing backends: local OTLP/Jaeger or Azure Monitor.

Azure credentials remain environment-only. Do not configure both backends.
"""
import os

def configure(app, service):
    azure=os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")
    otlp=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if azure and otlp:
        raise RuntimeError("Select one tracing backend: Azure Monitor or OTLP.")
    if not azure and not otlp:
        return
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    resource=Resource.create({"service.name":service,"service.version":"2.0.0"})
    if azure:
        from azure.monitor.opentelemetry import configure_azure_monitor
        # Disable automatic FastAPI instrumentation, then attach to our specific app.
        configure_azure_monitor(connection_string=azure,resource=resource,
            instrumentation_options={"fastapi":{"enabled":False}},disable_offline_storage=True)
    else:
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        provider=TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app,excluded_urls="health,metrics,api/spans")
    # HTTPX supplies W3C trace context for service-to-service requests.
    HTTPXClientInstrumentor().instrument()
