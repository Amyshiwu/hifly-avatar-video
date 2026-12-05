"""Use the locally authorized Hifly MCP when it is unavailable in the chat."""

import argparse
import json
import os
import select
import subprocess
import sys
import time

SERVER = "hifly"
ENDPOINT = "https://hifly.cc/mcp"
TOOLS = (
    "list_avatars",
    "list_voices",
    "get_account_capabilities",
    "upload_material",
    "create_video_by_director",
    "create_video_by_tts",
    "create_video_by_audio",
    "get_task_status",
)


class AppServer:
    def __init__(self, process):
        self.process = process
        self.request_id = 0
        self.buffer = b""

    def send(self, message):
        self.process.stdin.write((json.dumps(message) + "\n").encode())
        self.process.stdin.flush()

    def request(self, method, params):
        self.request_id += 1
        self.send({"id": self.request_id, "method": method, "params": params})
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            while b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                response = json.loads(line)
                if response.get("id") != self.request_id:
                    continue
                if "error" in response:
                    raise RuntimeError(response["error"]["message"])
                return response["result"]

            remaining = max(0, deadline - time.monotonic())
            if not select.select([self.process.stdout], [], [], remaining)[0]:
                break
            chunk = os.read(self.process.stdout.fileno(), 65536)
            if not chunk:
                break
            self.buffer += chunk

        raise RuntimeError(f"No app-server response for {method}. Check the task before retrying a creation call.")


def call_tool(tool, arguments):
    registration = json.loads(subprocess.check_output(
        ["codex", "mcp", "get", "--json", SERVER], timeout=15
    ))
    transport = registration.get("transport", {})
    if not registration.get("enabled") or transport.get("url") != ENDPOINT:
        raise RuntimeError("The enabled Hifly MCP registration could not be verified.")
    if any(transport.get(key) for key in (
        "bearer_token_env_var", "http_headers", "env_http_headers", "http_headers_helper"
    )):
        raise RuntimeError("This fallback expects the standard Hifly OAuth registration. Use the configured MCP directly.")

    enabled = registration.get("enabled_tools")
    disabled = registration.get("disabled_tools") or []
    if tool in disabled or (enabled is not None and tool not in enabled):
        raise RuntimeError(f"{tool} is disabled in the Codex MCP configuration.")

    # Start only Hifly in this process and let Codex handle OAuth credentials.
    override = f'mcp_servers={{{SERVER}={{url="{ENDPOINT}"}}}}'
    with subprocess.Popen(
        ["codex", "app-server", "--stdio", "-c", override],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as process:
        try:
            app = AppServer(process)
            app.request("initialize", {
                "clientInfo": {"name": "hifly_avatar_video", "version": "1.0"},
                "capabilities": {"experimentalApi": True},
            })
            app.send({"method": "initialized"})
            thread = app.request("thread/start", {"ephemeral": True})["thread"]
            return app.request("mcpServer/tool/call", {
                "threadId": thread["id"],
                "server": SERVER,
                "tool": tool,
                "arguments": arguments,
            })
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=TOOLS)
    args = parser.parse_args()
    try:
        arguments = json.load(sys.stdin)
        if not isinstance(arguments, dict):
            raise ValueError("MCP arguments must be a JSON object.")
        result = call_tool(args.tool, arguments)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1

    payload = result.get("structuredContent")
    if payload is None:
        payload = result
    print(json.dumps(payload, ensure_ascii=False))
    return int(bool(result.get("isError")))


if __name__ == "__main__":
    sys.exit(main())
