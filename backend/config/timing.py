from time import perf_counter

from django.conf import settings
from django.db import connection


class RequestTiming:
    """Expose aggregate timing to explicitly enabled local test clients."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.CAREOS_TIMING or not request.path.startswith("/api/v1/"):
            return self.get_response(request)
        elapsed_sql = 0.0
        queries = 0

        def measure(execute, sql, params, many, context):
            nonlocal elapsed_sql, queries
            start = perf_counter()
            try:
                return execute(sql, params, many, context)
            finally:
                elapsed_sql += (perf_counter() - start) * 1000
                queries += 1

        start = perf_counter()
        with connection.execute_wrapper(measure):
            response = self.get_response(request)
        elapsed = (perf_counter() - start) * 1000
        response["Server-Timing"] = f"app;dur={elapsed:.3f}, sql;dur={elapsed_sql:.3f}, queries;desc=\"{queries}\""
        return response
