"""MCP client for discovery/calls when the host has not reloaded new servers yet."""
import argparse
import asyncio
import json
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['list', 'call'])
    parser.add_argument('tool', nargs='?')
    parser.add_argument('--arguments', default='{}', help='Tool arguments as a JSON object')
    parser.add_argument('--output', help='Save the complete structured response')
    args = parser.parse_args()
    launcher = str(Path(__file__).resolve().with_name('launch.sh'))
    async with stdio_client(StdioServerParameters(command=launcher, args=[])) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            if args.action == 'list':
                result = await session.list_tools()
            else:
                if not args.tool: parser.error('call requires a tool name')
                result = await session.call_tool(args.tool, json.loads(args.arguments))
            payload = result.model_dump(mode='json', by_alias=True, exclude_none=True)
            if args.output:
                path = Path(args.output).expanduser().resolve()
                if path.exists(): raise ValueError('Output exists; choose a new path')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
                print(json.dumps({'output_path': str(path), 'isError': payload.get('isError', False)}))
            else:
                print(json.dumps(payload, ensure_ascii=False))


if __name__ == '__main__':
    asyncio.run(main())
