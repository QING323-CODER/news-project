from fastapi import  HTTPException
from sqlalchemy.exc import SQLAlchemyError,IntegrityError
from utils.exception import http_exception_handler, integrity_error_handler, general_exception_handler, sqlalchemy_error_handler

def register_exception_handlers(app):

    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(IntegrityError, integrity_error_handler)
    app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)
    app.add_exception_handler(Exception, general_exception_handler)
