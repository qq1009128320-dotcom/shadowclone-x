"""
影分身API服务 - 主应用
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import logging
import time

from config.settings import settings
from app.core.dependencies import pool_dependency
from app.routes import memory, auth, admin, stats, reflux, adapter, monitor

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("shadowclone-api")


def create_app() -> FastAPI:
    """创建FastAPI应用"""
    
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="影分身Agent记忆协同系统 - REST API服务",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    
    # CORS中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # 全局异常处理
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled exception: {exc}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": "internal_error",
                "message": "Internal server error",
            },
        )
    
    # 请求日志中间件
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start_time = time.time()
        response = await call_next(request)
        process_time = time.time() - start_time
        logger.info(
            f"{request.method} {request.url.path} - {response.status_code} "
            f"({process_time:.3f}s)"
        )
        return response
    
    # 注册路由
    app.include_router(memory.router, prefix="/api/v1/memory", tags=["记忆"])
    app.include_router(auth.router, prefix="/api/v1/auth", tags=["认证"])
    app.include_router(admin.router, prefix="/api/v1/admin", tags=["管理"])
    app.include_router(stats.router, prefix="/api/v1/stats", tags=["统计"])
    app.include_router(reflux.router, prefix="/api/v1/reflux", tags=["回流"])
    app.include_router(adapter.router, prefix="/api/v1/adapter", tags=["适配器"])
    app.include_router(monitor.router, prefix="/api/v1/monitor", tags=["监控"])
    
    # 健康检查
    @app.get("/health", tags=["健康"])
    async def health_check():
        return {"status": "healthy", "version": settings.APP_VERSION}
    
    # 根路由
    @app.get("/", tags=["根"])
    async def root():
        return {
            "name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "docs": "/docs",
            "endpoints": {
                "memory": "/api/v1/memory",
                "auth": "/api/v1/auth",
                "admin": "/api/v1/admin",
                "stats": "/api/v1/stats",
            },
        }
    
    # 应用关闭时清理
    @app.on_event("shutdown")
    async def shutdown_event():
        pool_dependency.close()
        logger.info("Application shutdown - cleaned up resources")
    
    return app


# 创建应用实例
app = create_app()
