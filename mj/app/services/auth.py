import jwt
from fastapi import HTTPException, status

from mj.app.schemas import CurrentUser
from mj.common.settings import get_settings


def authorized_user(
        authorization: str | None,
        *inner_role
) -> CurrentUser:
    """
    功能：根据用户携带的认证信息和接口内部要求的角色，做校验
    1、校验没有通过，则直接抛出异常
    2、校验通过，返回认证后的用户信息：CurrentUser
    :param authorization:
    :param inner_role:
    :return:
    """
    # 1、判断是否携带了认证信息
    if not authorization:
        # 没有携带认证信息，则直接抛出异常
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="认证失败，未通过")

    # 2、判断携带认证信息的权限是不是接口要求的
    # 2.1、获取认证信息的令牌
    access_token = authorization.split(" ", 1)[1]

    # 2.2、解码
    current_user = decode_access_token(access_token)

    # 2.4、获取用户角色
    if current_user.role not in inner_role:
        raise HTTPException(status_code=status.HTTP_403_UNAUTHORIZED, detail="用户暂无访问权限")

    # 最后将数据返回
    return current_user


def decode_access_token(access_token: str) -> CurrentUser:
    """
    解密：根据用户令牌解密后获取用户信息
    :param access_token:
    :return:
    """
    settings = get_settings()

    payload = jwt.decode(jwt=access_token, key=settings.jwt_secret, algorithms=[settings.jwt_algorithm])

    return CurrentUser.model_validate(payload)


def encode_access_token(user_id: str) -> str:
    """
    生成身份信息
    """
    settings = get_settings()
    # 载荷部分
    current_user = CurrentUser(user_id=user_id)
    # 生成token
    access_token = jwt.encode(current_user.model_dump(), key=settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return access_token











