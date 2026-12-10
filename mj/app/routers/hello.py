from fastapi import APIRouter

router = APIRouter(tags=["测试使用hello代码"])

@router.get("/hello")
async def get_hello():
    return "hello mj"

