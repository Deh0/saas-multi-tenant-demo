from django.db import connection
from django.http import JsonResponse


def saude(request):
    """GET /api/v1/health/: o sistema está de pé e o banco responde?

    Usado por monitores externos (ex.: UptimeRobot, Better Stack) para avisar se o site cair.
    Não revela nada além de "ok" ou "erro".
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:  # noqa: BLE001
        return JsonResponse({"status": "erro"}, status=503)
    return JsonResponse({"status": "ok"})
