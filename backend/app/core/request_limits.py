"""Bound incoming body before multipart parsing, including chunked uploads."""
from uuid import uuid4

from starlette.responses import JSONResponse

from app.domain.parser import MAX_UPLOAD


class BoundedBodyMiddleware:
    def __init__(self,app):
        self.app=app

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http" or scope["method"] not in {"POST","PUT","PATCH"}:
            return await self.app(scope,receive,send)
        limit=MAX_UPLOAD+65536 if scope["path"]=="/api/v1/imports" else 65536
        async def reject():
            cid=str(uuid4())
            response=JSONResponse({"error":{"code":"UPLOAD_TOO_LARGE","message":"Request body exceeds limit.",
                "details":{}},"correlation_id":cid},status_code=413,
                headers={"X-Correlation-ID":cid,"Cache-Control":"no-store"})
            await response(scope,receive,send)
        lengths=[value for key,value in scope["headers"] if key==b"content-length"]
        if lengths:
            try:
                if len(lengths)!=1 or int(lengths[0])<0 or int(lengths[0])>limit:
                    return await reject()
            except ValueError:
                return await reject()
        chunks=[]
        size=0
        while True:
            message=await receive()
            if message["type"]=="http.disconnect":
                return
            chunk=message.get("body",b"")
            size+=len(chunk)
            if size>limit:
                return await reject()
            chunks.append(chunk)
            if not message.get("more_body",False):
                break
        body=b"".join(chunks)
        delivered=False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered=True
                return {"type":"http.request","body":body,"more_body":False}
            return await receive()
        return await self.app(scope,replay,send)
