import os
import json
import logging
from opentelemetry import trace, metrics
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

# Log correlation imports
from opentelemetry._logs import set_logger_provider
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter

# Metrics imports
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter

# 1. Define the service name resource
resource = Resource(attributes={
    "service.name": "ninaivaatral-brain"
})

# 2. Configure Distributed Tracing
trace_provider = TracerProvider(resource=resource)
trace.set_tracer_provider(trace_provider)
otlp_trace_exporter = OTLPSpanExporter(endpoint="http://localhost:4317", insecure=True)
trace_provider.add_span_processor(BatchSpanProcessor(otlp_trace_exporter))
tracer = trace.get_tracer("ninaivaatral-tracer")

# 3. Configure Structured Correlated Logging
logger_provider = LoggerProvider(resource=resource)
set_logger_provider(logger_provider)
otlp_log_exporter = OTLPLogExporter(endpoint="http://localhost:4317", insecure=True)
logger_provider.add_log_record_processor(BatchLogRecordProcessor(otlp_log_exporter))

# Custom JSON Log Formatter to inject Active Trace/Span contexts
class OTelJsonFormatter(logging.Formatter):
    def format(self, record):
        current_span = trace.get_current_span()
        span_context = current_span.get_span_context()
        
        log_payload = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        
        # Inject trace metadata if a trace is active
        if span_context.is_valid:
            log_payload["trace_id"] = f"{span_context.trace_id:032x}"
            log_payload["span_id"] = f"{span_context.span_id:16x}"
            
        # Add custom extra context fields if present
        if hasattr(record, "extra_context"):
            log_payload.update(record.extra_context)
            
        return json.dumps(log_payload)

# Initialize logging system
root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)

# OTel log handler
otel_handler = LoggingHandler(level=logging.INFO, logger_provider=logger_provider)
otel_handler.setFormatter(OTelJsonFormatter())
root_logger.addHandler(otel_handler)

# Standard console handler formatted as JSON
console_handler = logging.StreamHandler()
console_handler.setFormatter(OTelJsonFormatter())
root_logger.addHandler(console_handler)

# 4. Configure Custom Metrics
metric_reader = PeriodicExportingMetricReader(
    OTLPMetricExporter(endpoint="http://localhost:4317", insecure=True)
)
meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
metrics.set_meter_provider(meter_provider)
meter = metrics.get_meter("ninaivaatral-meter")

# Custom metric definitions
trade_decisions_counter = meter.create_counter(
    name="trade_decisions_total",
    description="Total trade setup evaluations requested by the C# engine",
    unit="1"
)

token_usage_counter = meter.create_counter(
    name="llm_token_usage_total",
    description="Cumulative input and output tokens consumed by AI models",
    unit="1"
)

vector_search_duration_histogram = meter.create_histogram(
    name="vector_search_duration_ms",
    description="Latency of the Cognee Vector similarity search",
    unit="ms"
)

pacing_queue_length_gauge = meter.create_gauge(
    name="pacing_queue_length",
    description="Number of unprocessed payloads waiting in the IngestionQueue WAL",
    unit="1"
)

trade_slippage_ticks_histogram = meter.create_histogram(
    name="trade_slippage_ticks",
    description="Execution slippage in tick increments for each filled order",
    unit="1"
)

graph_database_size_gauge = meter.create_gauge(
    name="graph_database_size_bytes",
    description="Total file size of the SQLite Cognee graph database",
    unit="By"
)

graph_complexity_gauge = meter.create_gauge(
    name="graph_complexity_count",
    description="Total entities and relationships extracted",
    unit="1"
)
