"""
JSON-RPC 2.0 & Model Context Protocol (MCP) Schemas
Strict protocol data models and error standards compliant with MCP 2024 specification.
Author: Shruti Bawase
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, Any, List, Optional, Union

# Standard JSON-RPC 2.0 Specification Error Codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

@dataclass
class JSONRPCError:
    code: int
    message: str
    data: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        d = {"code": self.code, "message": self.message}
        if self.data is not None:
            d["data"] = self.data
        return d

@dataclass
class JSONRPCRequest:
    method: str
    id: Optional[Union[str, int]] = None
    jsonrpc: str = "2.0"
    params: Optional[Dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JSONRPCRequest":
        if not isinstance(data, dict):
            raise ValueError("Request payload must be a JSON object")
        if data.get("jsonrpc") != "2.0":
            raise ValueError("Invalid jsonrpc version. Must be '2.0'")
        if "method" not in data or not isinstance(data["method"], str):
            raise ValueError("Field 'method' is required and must be a string")
        return cls(
            jsonrpc=data["jsonrpc"],
            method=data["method"],
            id=data.get("id"),
            params=data.get("params", {})
        )

@dataclass
class JSONRPCResponse:
    id: Optional[Union[str, int]]
    jsonrpc: str = "2.0"
    result: Optional[Any] = None
    error: Optional[JSONRPCError] = None

    def to_dict(self) -> Dict[str, Any]:
        resp: Dict[str, Any] = {
            "jsonrpc": self.jsonrpc,
            "id": self.id
        }
        if self.error is not None:
            resp["error"] = self.error.to_dict()
        else:
            resp["result"] = self.result
        return resp

@dataclass
class ToolDefinition:
    name: str
    description: str
    inputSchema: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

@dataclass
class TextContent:
    text: str
    type: str = "text"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
