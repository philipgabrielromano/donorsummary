"""
OpenTelemetry tracing — off unless OTEL_EXPORTER_OTLP_ENDPOINT is set.

`setup_tracing()` is called at the top of main.py, before requests and the
OpenAI client are imported. Without the endpoint variable (or with
OTEL_SDK_DISABLED=true) it returns at once and imports nothing, so a run
behaves exactly as it did before. `run_job()` then wraps the whole run in one
span and sends what was recorded before the process exits.

Configuration is the standard OpenTelemetry environment:
  OTEL_EXPORTER_OTLP_ENDPOINT   where traces are sent (required to enable)
  OTEL_EXPORTER_OTLP_HEADERS    auth header for that endpoint
  OTEL_SERVICE_NAME             defaults to Render's RENDER_SERVICE_NAME
  OTEL_TRACES_SAMPLER / _ARG    optional sampling, e.g. traceidratio / 0.5

These must be real environment variables. A local .env file is loaded later,
by Config.from_env(), which is too late to turn tracing on.

What a trace holds: how long the run took, whether it failed, and for each
outbound call (Microsoft Graph, OpenAI) the method, host, path, status code
and duration. It never holds the prompt, the model's answer, the PDF, an
email, a header or a request body, and URL query strings are removed before
export. Exceptions are reduced to their type, because their messages can
quote a URL with its query string or part of a response.

A failure to start tracing is printed and swallowed: observability must never
be the reason the report is not sent.
"""

import os
import sys
from typing import Callable

# The Render service name. Used for the run's span and as the service name
# when neither OTEL_SERVICE_NAME nor RENDER_SERVICE_NAME is set.
JOB_NAME = "donor-count-reporter"

# Attributes that hold a URL or request target: keep the path, drop the query string.
URL_ATTRIBUTES = ("http.url", "url.full", "http.target")
# Attributes that are a query string: never exported.
DROPPED_ATTRIBUTES = ("url.query",)

# Set by setup_tracing() once tracing is running; None means tracing is off.
_provider = None


def tracing_requested() -> bool:
    return bool(os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")) and (
        os.environ.get("OTEL_SDK_DISABLED", "").strip().lower() != "true"
    )


def setup_tracing() -> None:
    if not tracing_requested():
        return
    try:
        _start()
    except Exception as exc:  # including ImportError when the packages are absent
        print(f"[otel] tracing not started: {exc!r}", file=sys.stderr, flush=True)


def strip_query(value):
    """Cut a URL at its first `?` or `#`, so query strings never leave the process."""
    if not isinstance(value, str):
        return value
    for marker in ("?", "#"):
        value = value.split(marker, 1)[0]
    return value


def clean_attributes(attributes) -> dict:
    cleaned = {}
    for key, value in (attributes or {}).items():
        if key in DROPPED_ATTRIBUTES:
            continue
        cleaned[key] = strip_query(value) if key in URL_ATTRIBUTES else value
    return cleaned


def run_job(job: Callable[[], None]) -> None:
    """Run the job. With tracing on, the run is one span and is sent before returning.

    Whatever the job raises is re-raised unchanged, so the exit code stays the same.
    """
    if _provider is None:
        job()
        return

    from opentelemetry.trace import StatusCode

    tracer = _provider.get_tracer("main")
    try:
        # The span's own exception handling is off because it ignores SystemExit,
        # and main() ends a failed run with sys.exit(1).
        with tracer.start_as_current_span(
            JOB_NAME, record_exception=False, set_status_on_exception=False
        ) as span:
            try:
                job()
            except BaseException as exc:
                if not (isinstance(exc, SystemExit) and exc.code in (None, 0)):
                    span.record_exception(exc)
                    span.set_status(StatusCode.ERROR)
                raise
    finally:
        # A cron run exits right after the job, so send the spans now and wait
        # at most ten seconds for the endpoint.
        try:
            _provider.force_flush(10000)
        except Exception as exc:
            print(f"[otel] flush failed: {exc!r}", file=sys.stderr, flush=True)


def _start() -> None:
    global _provider

    # Every OpenTelemetry import lives in this function (and in run_job), so a
    # run with tracing off never loads the package.
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.requests import RequestsInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import Event, ReadableSpan, TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter
    from opentelemetry.trace import Status

    def sanitized(span: ReadableSpan) -> ReadableSpan:
        # A finished span is read-only, so export a cleaned copy instead.
        events = []
        for event in span.events:
            attributes = clean_attributes(event.attributes)
            if event.name == "exception":
                attributes = {
                    key: value
                    for key, value in attributes.items()
                    if key == "exception.type"
                }
            events.append(Event(event.name, attributes, event.timestamp))
        return ReadableSpan(
            name=span.name,
            context=span.context,
            parent=span.parent,
            resource=span.resource,
            attributes=clean_attributes(span.attributes),
            events=events,
            links=span.links,
            kind=span.kind,
            # The status description repeats the exception message; keep the code only.
            status=Status(span.status.status_code),
            start_time=span.start_time,
            end_time=span.end_time,
            instrumentation_scope=span.instrumentation_scope,
        )

    class SanitizingExporter(SpanExporter):
        """Wraps the OTLP exporter so every span is cleaned before it is sent.

        If cleaning ever fails the batch is dropped by the span processor, so
        nothing is exported uncleaned.
        """

        def __init__(self, inner: SpanExporter) -> None:
            self._inner = inner

        def export(self, spans):
            return self._inner.export([sanitized(span) for span in spans])

        def shutdown(self) -> None:
            self._inner.shutdown()

        def force_flush(self, timeout_millis: int = 30000) -> bool:
            return self._inner.force_flush(timeout_millis)

    service_name = (
        os.environ.get("OTEL_SERVICE_NAME")
        or os.environ.get("RENDER_SERVICE_NAME")
        or JOB_NAME
    )
    attributes = {"service.name": service_name}
    if os.environ.get("RENDER_GIT_COMMIT"):
        attributes["service.version"] = os.environ["RENDER_GIT_COMMIT"]
    if os.environ.get("RENDER_INSTANCE_ID"):
        attributes["service.instance.id"] = os.environ["RENDER_INSTANCE_ID"]

    # The sampler comes from OTEL_TRACES_SAMPLER, and the exporter reads its
    # endpoint and headers from the OTEL_EXPORTER_OTLP_* variables. No signal
    # handler is installed.
    provider = TracerProvider(resource=Resource.create(attributes))
    provider.add_span_processor(BatchSpanProcessor(SanitizingExporter(OTLPSpanExporter())))
    trace.set_tracer_provider(provider)

    # Microsoft Graph calls go through requests; the OpenAI client goes through
    # httpx. Both record the method, URL and status of a call and nothing else.
    RequestsInstrumentor().instrument(tracer_provider=provider)
    HTTPXClientInstrumentor().instrument(tracer_provider=provider)

    _provider = provider
    print(f"[otel] tracing enabled for {service_name}", flush=True)
