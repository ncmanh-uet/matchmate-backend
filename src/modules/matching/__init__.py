"""Các DTO được phép import trực tiếp từ package matching.

Ví dụ: ``from src.modules.matching import CreateMatchingInput``.
Các DTO gốc nằm trong records.py; schema HTTP nằm riêng trong schemas.py.
"""

from .records import (
    CreateMatchingInput,
    MatchingRequestRecord,
    MatchingResult,
    MatchingSuggestion,
    SuggestedMember,
)

# Danh sách tên được lấy khi dùng ``from src.modules.matching import *``.
# __all__ cũng ghi rõ các tên mà package chủ động cung cấp cho bên gọi.
__all__ = [
    "CreateMatchingInput",
    "MatchingRequestRecord",
    "MatchingResult",
    "MatchingSuggestion",
    "SuggestedMember",
]
