from pydantic import BaseModel, Field, ConfigDict
from typing import Optional


class UserRequest(BaseModel):
    username:str
    password:str

class UserInfoBase(BaseModel):
    nickname:Optional[str] = Field(None,max_length=50,description="昵称")
    avatar:Optional[str] = Field(None,max_length=255,description="用户头像")
    gender:Optional[str] = Field(None,max_length=10,description="用户性别")
    bio:Optional[str] = Field(None,max_length=500,description="用户简介")

class UserInfoResponse(UserInfoBase):
    id:int
    username:str
    model_config=ConfigDict(
        from_attributes=True,
    )

class UserAuthResponse(BaseModel):
    token:str
    user_info:UserInfoResponse = Field(...,alias="userInfo")

    model_config=ConfigDict(
        populate_by_name=True,
        from_attributes=True,
    )

class UserUpdateRequest(UserInfoBase):
    nickname: str=None
    avatar: str=None
    gender: str=None
    bio: str=None
    phone: str=None

class UserChangePasswordRequest(BaseModel):
    old_password:str = Field(...,min_length=6,max_length=255,alias="oldPassword",description="旧密码")
    new_password:str = Field(...,min_length=6,max_length=255,alias="newPassword",description="新密码")
