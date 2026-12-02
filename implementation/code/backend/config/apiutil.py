from rest_framework import status
from rest_framework.response import Response


def error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({'detail': message}, status=code)


def forbidden(message='You do not have permission for this action.'):
    return error(message, status.HTTP_403_FORBIDDEN)


def ok(data=None):
    return Response(data if data is not None else {'detail': 'ok'})
