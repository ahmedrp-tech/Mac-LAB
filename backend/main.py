"""Composition root: local-only demo API, no frontend or physics dependencies here."""
from contextlib import asynccontextmanager
import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from backend.api.routes import router
from backend.schemas import StreamPacket
from backend.services.runs import RunRegistry,RunError
from backend.services.sessions import Sessions,guest_owner
from backend.services.accounts import Accounts
from backend.services.database import Database

MAX_BODY=65536

class LocalBoundary:
    """Bound request bodies, reject browser cross-origin mutations, no CORS.
    Public deployment requires real authentication and additional hardening.
    """
    def __init__(self,app): self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http': return await self.app(scope,receive,send)
        h=dict(scope['headers']); method=scope['method']
        async def reject(code,msg):
            await JSONResponse({'detail':msg},status_code=code)(scope,receive,send)
        if method in ('POST','PUT','PATCH','DELETE'):
            origin=h.get(b'origin')
            host=h.get(b'host',b'')
            if origin and origin not in (b'http://'+host,b'https://'+host):
                return await reject(403,'cross-origin mutation rejected')
            body=b''
            while True:
                message=await receive()
                if message['type']=='http.disconnect': return
                body+=message.get('body',b'')
                if len(body)>MAX_BODY: return await reject(413,'request body too large')
                if not message.get('more_body',False): break
            delivered=False
            raw_receive=receive
            async def receive():
                nonlocal delivered
                if not delivered:
                    delivered=True; return {'type':'http.request','body':body,'more_body':False}
                return await raw_receive()
        async def secure_send(message):
            if message['type']=='http.response.start':
                headers=message['headers']
                headers.extend([(b'x-content-type-options',b'nosniff'),(b'x-frame-options',b'DENY'),(b'referrer-policy',b'no-referrer')])
                if not any(k==b'cache-control' for k,v in headers): headers.append((b'cache-control',b'no-store'))
            await send(message)
        await self.app(scope,receive,secure_send)


class SPAStaticFiles(StaticFiles):
    """Support client-side routes once Phase 3 is built; never mask API 404s."""
    async def get_response(self,path,scope):
        try:
            return await super().get_response(path,scope)
        except StarletteHTTPException as exc:
            static_path = Path(path)  # Starlette normalizes to native filesystem separators.
            if (exc.status_code == 404 and scope['method'] in ('GET', 'HEAD')
                    and not static_path.suffix and static_path.parts[:1] not in (('api',), ('assets',))):
                return await super().get_response('index.html',scope)
            raise


def create_app(database_path=None):
    data=Database(Path(database_path or os.environ.get('MAC_DATABASE', 'data/mac_lab.sqlite3')))
    @asynccontextmanager
    async def lifespan(app):
        data.migrate()
        data.clear_guest_archives()
        yield
        app.state.runs.close()
    app=FastAPI(title='MAC Simulation API',version='1.0.0',lifespan=lifespan)
    app.state.database=data; app.state.accounts=Accounts(data)
    app.state.runs=RunRegistry(data)
    app.state.sessions=Sessions(lambda token: app.state.runs.close_owner(guest_owner(token)))
    app.add_middleware(LocalBoundary)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','[::1]','testserver'])
    @app.exception_handler(RunError)
    async def run_error(request:Request,exc:RunError): return JSONResponse({'detail':str(exc)},status_code=exc.status)
    # Pydantic may include the input itself in validation errors (NaN, Infinity).
    # Return safe error details rather than serializing invalid JSON values.
    from fastapi.exceptions import RequestValidationError
    @app.exception_handler(RequestValidationError)
    async def validation_error(request:Request,exc:RequestValidationError):
        return JSONResponse({'detail':[{'loc':list(e['loc']),'msg':e['msg'],'type':e['type']} for e in exc.errors()]},status_code=422)
    app.include_router(router)
    # Include SSE packet schema in exported OpenAPI components even though its
    # media type is a string stream rather than a conventional JSON response.
    original=app.openapi
    def openapi():
        spec=original(); models=StreamPacket.model_json_schema(ref_template='#/components/schemas/{model}')
        schemas=spec.setdefault('components',{}).setdefault('schemas',{})
        for name,value in models.pop('$defs',{}).items(): schemas.setdefault(name,value)
        schemas['StreamPacket']=models
        return spec
    app.openapi=openapi
    dist=Path(__file__).resolve().parents[1]/'frontend'/'dist'
    if (dist/'index.html').is_file(): app.mount('/',SPAStaticFiles(directory=dist,html=True),name='frontend')
    else:
        @app.get('/',include_in_schema=False)
        def root(): return {'service':'MAC Simulation API','docs':'/docs','frontend':'UI build not found; run npm run build in frontend/'}
    return app

app=create_app()
