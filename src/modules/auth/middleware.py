import re
from uuid import uuid4

import jwt
from fastapi import Request
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from src.common.config import load_settings
from src.common.error_handlers import (
    DATABASE_FAILURES,
    database_failure,
    make_error_response,
    rate_limit_response,
)
from src.modules.auth.dependencies import lookup_authenticated_user
from src.modules.auth.route_access import requires_authentication


class JwtMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        request.state.request_id = getattr(request.state, "request_id", None) or uuid4().hex
        request.state.principal = None

        def unauthorized() -> Response:
            return make_error_response(
                request,
                status_code=401,
                code="UNAUTHORIZED",
                message="Yêu cầu đăng nhập bằng token hợp lệ",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if request.method != "OPTIONS":
            authorization = request.headers.get("Authorization")

            if authorization is None:
                if requires_authentication(request):
                    return unauthorized()
            else:
                parts = authorization.split()
                if len(parts) != 2 or parts[0].lower() != "bearer":
                    return unauthorized()

                settings = load_settings()

                try:
                    claims = jwt.decode(
                        parts[1],
                        settings.jwt_secret_key,
                        algorithms=["HS256"],
                        options={"require": ["sub", "iat", "exp"]},
                    )

                    subject = claims["sub"]
                    if not isinstance(subject, str) or not re.fullmatch(
                        r"[1-9][0-9]{0,18}", subject
                    ):
                        raise jwt.InvalidTokenError()

                    user_id = int(subject)
                    if user_id > 9223372036854775807:
                        raise jwt.InvalidTokenError()

                    if (
                        type(claims["iat"]) is not int
                        or type(claims["exp"]) is not int
                        or claims["exp"] <= claims["iat"]
                    ):
                        raise jwt.InvalidTokenError()

                except jwt.InvalidTokenError:
                    return unauthorized()

                try:
                    user = await run_in_threadpool(lookup_authenticated_user, user_id)
                except DATABASE_FAILURES as error:
                    return await database_failure(request, error)

                if user is None:
                    return unauthorized()

                request.state.principal = user
                if request.method in {"POST", "PUT", "PATCH", "DELETE"} and requires_authentication(
                    request
                ):
                    retry_after = request.app.state.auth_rate_limits.writes.retry_after(user.id)
                    if retry_after is not None:
                        return rate_limit_response(request, retry_after)

        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response
