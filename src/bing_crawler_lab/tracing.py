def set_trace_attribute(key: str, value: object) -> None:
    if value is None:
        return

    try:
        from opentelemetry import trace
    except Exception:
        return

    span = trace.get_current_span()
    if not span or not span.is_recording():
        return

    if isinstance(value, (str, bool, int, float)):
        span.set_attribute(key, value)
        return

    span.set_attribute(key, str(value))
