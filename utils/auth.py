from fastapi import Header,Depends,HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from crud import users_crud
from db_conf import get_db
from starlette import status

async def get_current_user(
        authorization: str = Header(...,alias="Authorization"),
        db: AsyncSession = Depends(get_db)
):
    token = authorization.replace("Bearer ","")
    user = await users_crud.get_user_by_token(db,token)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid token")
    return user
