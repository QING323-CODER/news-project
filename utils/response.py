from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder

def success_response(data = None, message: str = "success"):
    content = {
        "code": 200,
        "message": message,
        "data": data,
    }
    return JSONResponse(content=jsonable_encoder(content), media_type="application/json; charset=utf-8")
