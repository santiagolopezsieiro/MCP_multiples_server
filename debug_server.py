import subprocess
import json

print("=== Testing MongoDB MCP server ===")
proc = subprocess.Popen(
    [
        r"C:\nvm4w\nodejs\npx.cmd",
        "-y",
        "@mongodb-js/mongodb-mcp-server",
        "--connectionString",
        "mongodb+srv://admin:mipasswordsupersecreta123@clusterragtest.c5qpduk.mongodb.net/?appName=ClusterRagTest"
    ],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE
)

init_msg = json.dumps({
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1.0"}
    }
}) + "\n"

try:
    stdout, stderr = proc.communicate(input=init_msg.encode(), timeout=30)
    print("STDOUT:", stdout.decode())
    print("STDERR:", stderr.decode())
    print("Return code:", proc.returncode)
except subprocess.TimeoutExpired:
    proc.kill()
    stdout, stderr = proc.communicate()
    print("TIMEOUT - STDOUT:", stdout.decode())
    print("TIMEOUT - STDERR:", stderr.decode())