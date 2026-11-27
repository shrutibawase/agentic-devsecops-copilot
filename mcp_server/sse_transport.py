"""
Model Context Protocol (MCP) Server-Sent Events (SSE) & HTTP Transport
Enables remote clients, IDEs, and web platforms to query the MCP server over HTTP/SSE.
Author: Shruti Bawase
"""

import json
import logging
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from typing import Dict, Any, Optional
from mcp_server.server import process_mcp_request
from mcp_server.schemas import (
    JSONRPCResponse,
    JSONRPCError,
    PARSE_ERROR,
    INVALID_REQUEST
)

logger = logging.getLogger("MCP-SSETransport")

class MCPServerHandler(BaseHTTPRequestHandler):
    """
    HTTP handler implementing the MCP 2024 SSE transport specification.
    """
    def _set_headers(self, status: int = 200, content_type: str = "application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_OPTIONS(self):
        self._set_headers(204)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._set_headers(200)
            self.wfile.write(json.dumps({"status": "healthy", "service": "mcp-sse-server"}).encode("utf-8"))
        elif parsed.path == "/sse":
            # Initiate Server-Sent Events connection
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

            # Emit initial endpoint event per MCP SSE standard
            endpoint_event = "event: endpoint\ndata: /message\n\n"
            self.wfile.write(endpoint_event.encode("utf-8"))
            self.wfile.flush()
        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/message":
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length == 0:
                self._set_headers(400)
                err_resp = JSONRPCResponse(id=None, error=JSONRPCError(code=INVALID_REQUEST, message="Empty request body")).to_dict()
                self.wfile.write(json.dumps(err_resp).encode("utf-8"))
                return

            try:
                body = self.rfile.read(content_length).decode("utf-8")
                req_data = json.loads(body)
            except Exception as e:
                self._set_headers(400)
                err_resp = JSONRPCResponse(id=None, error=JSONRPCError(code=PARSE_ERROR, message=f"JSON Parse error: {str(e)}")).to_dict()
                self.wfile.write(json.dumps(err_resp).encode("utf-8"))
                return

            response = process_mcp_request(req_data)
            self._set_headers(200)
            self.wfile.write(json.dumps(response).encode("utf-8"))
        else:
            self._set_headers(404)
            self.wfile.write(json.dumps({"error": "Endpoint not found"}).encode("utf-8"))

def run_sse_server(host: str = "127.0.0.1", port: int = 8080):
    server = HTTPServer((host, port), MCPServerHandler)
    logger.info(f"Starting MCP SSE/HTTP transport server on http://{host}:{port} ...")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Stopping MCP SSE server.")
    finally:
        server.server_close()

if __name__ == "__main__":
    run_sse_server()
