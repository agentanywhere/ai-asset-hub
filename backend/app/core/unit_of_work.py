"""Commit a request's work before its response leaves the process.

FastAPI registers the teardown of a ``yield`` dependency on the exit stack that it
unwinds *after* ``await response(scope, receive, send)``. A session committed in
``get_db``'s teardown is therefore committed after the client has already been told
the write succeeded, which has two consequences we hit in production behaviour:

* A client that reads its own write on the next request can miss it, because that
  request arrives on a different pooled connection while the first transaction is
  still uncommitted. This is a race and fires rarely; it accounted for a family of
  functional harness failures where a create was acknowledged with a 201 and was then
  invisible to its own creator.
* A commit that fails cannot be reported. The 201 has gone; the row has not.

Committing inside the route handler closes both holes, because the handler returns
the response object to be sent rather than sending it. Doing it in an ``APIRoute``
subclass rather than in ninety handlers means every route is covered by
construction, and a handler can neither forget it nor opt out by accident.

Ordering, read out of the installed FastAPI 0.140.13 rather than assumed. In
``routing.request_response`` the send is performed by the caller of this route handler,
and a ``yield`` dependency's teardown is registered on ``fastapi_inner_astack``
(``dependencies/utils.py``), which unwinds only after that send:

    async with AsyncExitStack() as request_stack:      # holds get_db's teardown
        response = await f(request)                    # f is this route handler
        await response(scope, receive, send)           # the send

So committing inside ``f`` lands before the send, while the session is still open:

    endpoint -> commit_before_response (session alive) -> response sent -> teardown

Asserted, not assumed, by ``test_commit_precedes_response_send``, which fails against
the pre-fix code with ``['endpoint', 'sent:200', 'commit']``.
"""
from fastapi import Request, Response
from fastapi.routing import APIRoute


class CommitBeforeResponseRoute(APIRoute):
    """Route class that commits the request's session before the response is sent.

    Register it with ``APIRouter(route_class=CommitBeforeResponseRoute)``. Routes with
    no database dependency are unaffected: there is simply no session to commit.
    """

    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def commit_before_response(request: Request) -> Response:
            response = await original_handler(request)
            session = getattr(request.state, "db_session", None)
            if session is None:
                return response
            # Raising here discards the response that was about to be sent, so a
            # failed commit surfaces as a 500 instead of a success the caller cannot
            # act on. get_db's own except-block then rolls the session back.
            await session.commit()
            request.state.db_committed = True
            return response

        return commit_before_response
