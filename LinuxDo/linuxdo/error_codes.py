"""Error codes and unified error handling for API responses.

Provides structured error responses with error codes for better client handling.
Masks internal error details while logging them for debugging.
"""

from enum import Enum
from typing import Dict, Any, Optional
import logging

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class ErrorCode(str, Enum):
    """Error codes for API responses."""
    
    # Authentication & Authorization (1xxx)
    UNAUTHORIZED = "1001"
    INVALID_CREDENTIALS = "1002"
    SESSION_EXPIRED = "1003"
    FORBIDDEN = "1004"
    ACCOUNT_LOCKED = "1005"
    ACCOUNT_DISABLED = "1006"
    
    # Validation (2xxx)
    INVALID_INPUT = "2001"
    MISSING_REQUIRED_FIELD = "2002"
    INVALID_FORMAT = "2003"
    DUPLICATE_ENTRY = "2004"
    INVALID_PASSWORD = "2005"
    
    # Resource (3xxx)
    NOT_FOUND = "3001"
    RESOURCE_EXISTS = "3002"
    RESOURCE_LOCKED = "3003"
    
    # Rate Limiting (4xxx)
    RATE_LIMIT_EXCEEDED = "4001"
    TOO_MANY_REQUESTS = "4002"
    
    # External Services (5xxx)
    EXTERNAL_SERVICE_ERROR = "5001"
    AI_SERVICE_UNAVAILABLE = "5002"
    NOTIFICATION_FAILED = "5003"
    DATABASE_ERROR = "5004"
    
    # Internal (9xxx)
    INTERNAL_ERROR = "9001"
    NOT_IMPLEMENTED = "9002"
    MAINTENANCE = "9003"


# Error messages mapping (user-friendly messages)
ERROR_MESSAGES = {
    ErrorCode.UNAUTHORIZED: "未授权，请先登录",
    ErrorCode.INVALID_CREDENTIALS: "用户名或密码错误",
    ErrorCode.SESSION_EXPIRED: "会话已过期，请重新登录",
    ErrorCode.FORBIDDEN: "权限不足",
    ErrorCode.ACCOUNT_LOCKED: "账户已被锁定，请稍后再试",
    ErrorCode.ACCOUNT_DISABLED: "账户已被禁用",
    
    ErrorCode.INVALID_INPUT: "输入数据无效",
    ErrorCode.MISSING_REQUIRED_FIELD: "缺少必填字段",
    ErrorCode.INVALID_FORMAT: "数据格式错误",
    ErrorCode.DUPLICATE_ENTRY: "记录已存在",
    ErrorCode.INVALID_PASSWORD: "密码不符合要求",
    
    ErrorCode.NOT_FOUND: "资源不存在",
    ErrorCode.RESOURCE_EXISTS: "资源已存在",
    ErrorCode.RESOURCE_LOCKED: "资源已被锁定",
    
    ErrorCode.RATE_LIMIT_EXCEEDED: "请求过于频繁，请稍后再试",
    ErrorCode.TOO_MANY_REQUESTS: "请求次数超限",
    
    ErrorCode.EXTERNAL_SERVICE_ERROR: "外部服务错误",
    ErrorCode.AI_SERVICE_UNAVAILABLE: "AI服务暂时不可用",
    ErrorCode.NOTIFICATION_FAILED: "通知发送失败",
    ErrorCode.DATABASE_ERROR: "数据库错误",
    
    ErrorCode.INTERNAL_ERROR: "服务器内部错误",
    ErrorCode.NOT_IMPLEMENTED: "功能未实现",
    ErrorCode.MAINTENANCE: "系统维护中",
}


class APIError(Exception):
    """Base API error with structured information."""
    
    def __init__(
        self,
        code: ErrorCode,
        message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        http_status: int = 400
    ):
        """Initialize API error.
        
        Args:
            code: Error code
            message: Optional custom message (defaults to standard message)
            details: Optional additional details (for debugging, not exposed to client)
            http_status: HTTP status code to return
        """
        self.code = code
        self.message = message or ERROR_MESSAGES.get(code, "未知错误")
        self.details = details or {}
        self.http_status = http_status
        super().__init__(self.message)
    
    def to_dict(self, include_details: bool = False) -> Dict[str, Any]:
        """Convert error to dictionary for JSON response.
        
        Args:
            include_details: Whether to include internal details (for debugging)
        
        Returns:
            Error dictionary
        """
        error_dict = {
            "status": "error",
            "error": {
                "code": self.code.value,
                "message": self.message
            }
        }
        
        if include_details and self.details:
            error_dict["error"]["details"] = self.details
        
        return error_dict
    
    def log_error(self, logger: logging.Logger = None):
        """Log the error with full details.
        
        Args:
            logger: Optional logger instance (defaults to module logger)
        """
        logger = logger or log
        logger.error(
            f"API Error: {self.code.value} - {self.message}",
            extra={
                "error_code": self.code.value,
                "error_message": self.message,
                "error_details": self.details,
                "http_status": self.http_status
            }
        )


# Convenience functions for common errors

def unauthorized_error(message: str = None) -> APIError:
    """Create unauthorized error."""
    return APIError(ErrorCode.UNAUTHORIZED, message, http_status=401)


def forbidden_error(message: str = None) -> APIError:
    """Create forbidden error."""
    return APIError(ErrorCode.FORBIDDEN, message, http_status=403)


def not_found_error(resource: str = None) -> APIError:
    """Create not found error."""
    message = f"{resource}不存在" if resource else None
    return APIError(ErrorCode.NOT_FOUND, message, http_status=404)


def validation_error(message: str, field: str = None) -> APIError:
    """Create validation error."""
    details = {"field": field} if field else None
    return APIError(ErrorCode.INVALID_INPUT, message, details=details, http_status=400)


def rate_limit_error(retry_after: float = None) -> APIError:
    """Create rate limit error."""
    details = {"retry_after": retry_after} if retry_after else None
    return APIError(
        ErrorCode.RATE_LIMIT_EXCEEDED,
        details=details,
        http_status=429
    )


def account_locked_error(lockout_duration: float) -> APIError:
    """Create account locked error."""
    message = f"账户已被锁定{int(lockout_duration)}秒，请稍后再试"
    return APIError(
        ErrorCode.ACCOUNT_LOCKED,
        message,
        details={"lockout_duration": lockout_duration},
        http_status=403
    )


def internal_error(exception: Exception = None) -> APIError:
    """Create internal server error.
    
    Args:
        exception: Original exception (will be logged but not exposed)
    
    Returns:
        APIError with generic internal error message
    """
    details = {}
    if exception:
        details = {
            "exception_type": type(exception).__name__,
            "exception_message": str(exception)
        }
    
    error = APIError(
        ErrorCode.INTERNAL_ERROR,
        details=details,
        http_status=500
    )
    
    # Log the full exception details
    if exception:
        log.exception(
            f"Internal error: {type(exception).__name__}: {exception}",
            exc_info=exception
        )
    
    return error


def database_error(operation: str = None) -> APIError:
    """Create database error."""
    message = f"数据库操作失败: {operation}" if operation else None
    return APIError(ErrorCode.DATABASE_ERROR, message, http_status=500)


def external_service_error(service: str, message: str = None) -> APIError:
    """Create external service error."""
    msg = message or f"{service}服务暂时不可用"
    return APIError(
        ErrorCode.EXTERNAL_SERVICE_ERROR,
        msg,
        details={"service": service},
        http_status=503
    )
