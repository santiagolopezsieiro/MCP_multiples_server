from dotenv import load_dotenv
from anthropic import Anthropic
from mcp import ClientSession, StdioServerParameters
from contextlib import AsyncExitStack, asynccontextmanager
from mcp.types import JSONRPCMessage
from mcp.shared.message import SessionMessage
import json
import asyncio
import nest_asyncio
import subprocess
import sys
import anyio
import io

nest_asyncio.apply()

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

load_dotenv()


@asynccontextmanager
async def popen_stdio_client(server_params):
    """
    Custom stdio client using asyncio.create_subprocess_exec.
    Avoids ProactorEventLoop bug on Windows and the non-cancellable
    thread issue from anyio.to_thread.run_sync + blocking I/O.
    """
    proc = await asyncio.create_subprocess_exec(
        server_params.command,
        *server_params.args,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )

    read_stream_writer, read_stream = anyio.create_memory_object_stream(0)
    write_stream, write_stream_reader = anyio.create_memory_object_stream(0)

    async def stdout_reader():
        try:
            async with read_stream_writer:
                while True:
                    try:
                        chunk = await proc.stdout.readline()
                    except (BrokenPipeError, ConnectionResetError, ValueError):
                        break
                    if not chunk:
                        break
                    line = chunk.decode("utf-8", errors="replace").rstrip("\n\r")
                    if not line.strip():
                        continue
                    try:
                        message = JSONRPCMessage.model_validate_json(line)
                    except Exception as exc:
                        await read_stream_writer.send(exc)
                        continue
                    await read_stream_writer.send(SessionMessage(message))
        except anyio.ClosedResourceError:
            await anyio.lowlevel.checkpoint()

    async def stdin_writer():
        try:
            async with write_stream_reader:
                async for session_message in write_stream_reader:
                    json_str = session_message.message.model_dump_json(
                        by_alias=True, exclude_none=True
                    )
                    data = (json_str + "\n").encode("utf-8", errors="replace")
                    try:
                        proc.stdin.write(data)
                        await proc.stdin.drain()
                    except (BrokenPipeError, ConnectionResetError):
                        break
        except anyio.ClosedResourceError:
            await anyio.lowlevel.checkpoint()

    async with anyio.create_task_group() as tg:
        tg.start_soon(stdout_reader)
        tg.start_soon(stdin_writer)
        yield read_stream, write_stream

        # ----- cleanup: still inside taskgroup scope -----
        # Unblock writer (blocked on async for in write_stream_reader)
        write_stream_reader.close()
        # Unblock reader (blocked on proc.stdout.readline())
        if proc.stdout is not None:
            try:
                proc.stdout._transport.close()
            except Exception:
                pass
        if proc.stdin is not None:
            try:
                proc.stdin._transport.close()
            except Exception:
                pass
        for s in (read_stream, write_stream):
            try:
                s.close()
            except Exception:
                pass

    # ----- taskgroup exited; terminate child -----
    try:
        if proc.returncode is None:
            proc.terminate()
            _, _ = await asyncio.wait({asyncio.create_task(proc.wait())}, timeout=5.0)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


class MCP_ChatBot:
    def __init__(self):
        self.exit_stack = AsyncExitStack()
        self.anthropic = Anthropic()
        self.available_tools = []
        self.sessions = {}

    async def connect_to_server(self, server_name, server_config):
        try:
            server_params = StdioServerParameters(**server_config)

            stdio_transport = await self.exit_stack.enter_async_context(
                popen_stdio_client(server_params)
            )
            read, write = stdio_transport

            session = await self.exit_stack.enter_async_context(
                ClientSession(read, write)
            )

            await asyncio.wait_for(session.initialize(), timeout=60.0)
            await asyncio.sleep(1.0)  # También subí este sleep

            print(f"[CONNECTED] {server_name}")

            try:
                response = await session.list_tools()
                for tool in response.tools:
                    self.sessions[tool.name] = session
                    self.available_tools.append(
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "input_schema": tool.inputSchema,
                        }
                    )
            except Exception as e:
                print(f"[{server_name}] no tools ({e})")

        except asyncio.TimeoutError:
            print(f"[FAILED] {server_name} -> Timeout")
        except Exception as e:
            import traceback

            traceback.print_exc()
            print(f"[FAILED] {server_name} -> {e}")

    async def connect_to_servers(self):
        try:
            with open("server_config.json", "r") as file:
                data = json.load(file)

            servers = data.get("mcpServers", {})

            for server_name, server_config in servers.items():
                await self.connect_to_server(server_name, server_config)

        except Exception as e:
            print(f"Error loading server config: {e}")
            raise

    async def process_query(self, query):
        messages = [{"role": "user", "content": query}]

        while True:
            response = self.anthropic.messages.create(
                max_tokens=2024,
                model="claude-sonnet-4-6",
                tools=self.available_tools,
                messages=messages,
            )

            assistant_content = []
            tool_uses = []

            # Recolectar TODOS los bloques
            for content in response.content:
                assistant_content.append(content)
                if content.type == "text":
                    print(content.text)

                elif content.type == "tool_use":
                    tool_uses.append(content)

            # Agregar UNA sola respuesta assistant
            messages.append(
                {
                    "role": "assistant",
                    "content": assistant_content,
                }
            )

            # Si no hay tools → terminar
            if not tool_uses:
                break

            # Ejecutar tools
            for tool in tool_uses:
                session = self.sessions.get(tool.name)

                if not session:
                    print(f"Tool '{tool.name}' not found.")
                    continue

                print(f"\n[TOOL CALL] {tool.name}")
                print(f"ARGS: {tool.input}")

                try:
                    result = await asyncio.wait_for(
                        session.call_tool(tool.name, arguments=tool.input),
                        timeout=120.0,
                    )
                    print(f"[TOOL RESULT] {result.content}")
                except asyncio.TimeoutError:
                    print(f"\n⏱️ Timeout: el servidor MCP no respondió en 120s")
                    print("Reconectando...")
                    await self.cleanup()
                    await self.connect_to_servers()
                    print("Reconectado. Reintenta la consulta.")
                    return
                except OSError as e:
                    print(f"\n⚠️ Error de conexión con el servidor MCP: {e}")
                    print("Reconectando...")
                    await self.cleanup()
                    await self.connect_to_servers()
                    print("Reconectado. Reintenta la consulta.")
                    return

                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": tool.id,
                                "content": str(result.content),
                            }
                        ],
                    }
                )

    async def chat_loop(self):
        print("\nMCP Chatbot Started!")
        print("Type your queries or 'quit' to exit.")

        while True:
            try:
                query = input("\nQuery: ").strip()

                if not query:
                    continue

                if query.lower() == "quit":
                    break

                await self.process_query(query)

            except Exception as e:
                print(f"\nError: {str(e)}")

    async def cleanup(self):
        await self.exit_stack.aclose()
        self.available_tools.clear()
        self.sessions.clear()


async def main():
    chatbot = MCP_ChatBot()
    try:
        await chatbot.connect_to_servers()
        await chatbot.chat_loop()
    finally:
        await chatbot.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
