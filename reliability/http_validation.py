"""Return valid JSON even when the rejected Pydantic input was NaN/Infinity."""
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

async def safe_validation_error(request,exception):
    # Never echo the invalid input or arbitrary error context.
    return JSONResponse(status_code=422,content={"detail":[
        {"loc":list(error["loc"]),"msg":str(error["msg"]),"type":str(error["type"])}
        for error in exception.errors()]})

def configure_validation(app):
    app.add_exception_handler(RequestValidationError,safe_validation_error)
