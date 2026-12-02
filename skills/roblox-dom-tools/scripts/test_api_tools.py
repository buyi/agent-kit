"""Check credential redaction invariants and real API MCP request/response access."""
import asyncio
import json
from pathlib import Path
import tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from api_sanitize import sanitize, safe_headers, safe_body


def redaction_checks():
    fake = 'synthetic-private-value-for-validation'
    payload = {'rootPlaceId': 1234, 'placeId': 1234, 'authenticationTicket': fake,
               'otpCode': fake, 'joinScriptUrl': 'https://example.com/join?ticket=' + fake + '&placeId=1234',
               'nestedJson': json.dumps({'sessionId': fake, 'count': 3})}
    clean = sanitize(payload)
    assert fake not in json.dumps(clean)
    assert clean['rootPlaceId'] == 1234 and clean['placeId'] == 1234
    assert clean['nestedJson']['count'] == 3
    headers = safe_headers({'Authorization': 'Bearer ' + fake, 'Cookie': fake,
                            'Set-Cookie': fake, 'Content-Type': 'application/json'})
    assert fake not in json.dumps(headers) and headers['content-type'] == 'application/json'
    assert safe_body(json.dumps(list(range(100))).encode(), 'application/json')['original_item_count'] == 100
    assert fake not in json.dumps(safe_body(json.dumps({'value': fake}).encode(), 'application/json', True))
    return True


async def main():
    assert redaction_checks()
    root = Path(tempfile.mkdtemp(prefix='api-validation-', dir=Path.home() / '.local/share/roblox-dom-tools'))
    calls = []
    async with stdio_client(StdioServerParameters(command=str(Path(__file__).with_name('launch.sh')), args=[])) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            catalog = await session.list_tools()
            (root / 'tool-catalog.json').write_text(catalog.model_dump_json(indent=2))
            async def call(name, args):
                response = await session.call_tool(name, args)
                assert not response.isError, response.content
                value = response.structuredContent if response.structuredContent is not None else json.loads(next(c.text for c in response.content if c.type == 'text'))
                path = root / f'{len(calls):02d}-{name}.json'
                path.write_text(response.model_dump_json(indent=2))
                calls.append({'tool': name, 'arguments': args, 'result_path': str(path)})
                return value
            captured = await call('roblox_api_capture', {'start_ms': 1793625685000, 'end_ms': 1793625760000})
            assert captured['sanitized_before_persistence'] and captured['addon_removed']
            details = []
            for host, path in [('gamejoin.roblox.com', '/v1/join-game'), ('assetdelivery.roblox.com', '/v1/assets/batch'), ('games.roblox.com', '/v1/games'), ('notifications.roblox.com', '/v2/native-content/hydrate')]:
                endpoint = await call('roblox_api_endpoints', {'host': host, 'path_contains': path})
                assert endpoint['matching_records'] > 0
                exchange = await call('roblox_api_detail', {'flow_id': endpoint['endpoints'][0]['example_flow_ids'][0], 'max_body_chars': 64000})
                details.append(exchange['exchange'])
            schema = await call('roblox_api_schema', {'host': 'gamejoin.roblox.com', 'path_contains': '/v1/join-game'})
            assert '$.joinScript.PlaceId' in schema['fields']['response']
            join = details[0]
            assert join['request']['body']['value']['placeId'] == 122572082932179
            assert join['response']['body']['value']['authenticationTicket'] == '[REDACTED]'
            assert details[2]['response']['body']['value']['data'][0]['rootPlaceId'] != '[REDACTED]'
    summary = {'status': 'passed', 'tools': len(catalog.tools), 'redactionChecksPassed': True,
               'capture': captured, 'details': details, 'schema': schema, 'calls': calls}
    (root / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps({'status': 'passed', 'tools': len(catalog.tools), 'apiRecords': captured['record_count'], 'mcpCalls': len(calls), 'report': str(root / 'summary.json')}))


if __name__ == '__main__':
    asyncio.run(main())
