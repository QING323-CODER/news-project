from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from db_conf import get_db
from schemas.users_schema import UserRequest, UserUpdateRequest,UserChangePasswordRequest
from crud import users_crud
from starlette import status
from utils.response import success_response
from schemas.users_schema import UserAuthResponse,UserInfoResponse
from utils.auth import get_current_user
from models.users_model import User



router = APIRouter(prefix="/api/user",tags=["users"])

@router.post("/register")
async def register(user_data:UserRequest,db:AsyncSession = Depends(get_db)):
    existing_user = await users_crud.get_user_by_username(db, user_data.username)
    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户名已存在")
    user = await users_crud.create_user(db, user_data)
    token = await users_crud.create_token(db, user.id)

    response_data=UserAuthResponse(token=token,user_info=UserInfoResponse.model_validate(user))
    return success_response(message="注册成功",data=response_data )

@router.post("/login")
async def login(user_data:UserRequest,db:AsyncSession = Depends(get_db)):
    
    user = await users_crud.authenticate_user(db, user_data.username, user_data.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    token = await users_crud.create_token(db, user.id)
    response_data=UserAuthResponse(token=token,user_info=UserInfoResponse.model_validate(user))
    return success_response(message="登录成功",data=response_data )

@router.get("/info")
async def get_user_info(user: User = Depends(get_current_user)):
    return success_response(message="获取用户信息成功",data=UserInfoResponse.model_validate(user))

@router.put("/update")
async def update_user_info(user_data:UserUpdateRequest,user: User = Depends(get_current_user),db:AsyncSession = Depends(get_db)):
    user = await users_crud.update_user(db, user.username, user_data)
    return success_response(message="更新用户信息成功",data=UserInfoResponse.model_validate(user))
    
@router.put("/password")
async def update_password(password_data:UserChangePasswordRequest,user: User = Depends(get_current_user),db:AsyncSession = Depends(get_db)):
    success = await users_crud.change_password(db, user, password_data.old_password, password_data.new_password)
    if not success:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="旧密码错误")
    return success_response(message="更新用户密码成功",data=UserInfoResponse.model_validate(user))
