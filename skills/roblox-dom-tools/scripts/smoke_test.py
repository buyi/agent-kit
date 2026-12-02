"""Exercise real MCP discovery and file/DOM operations on supplied captured assets."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import shutil
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--assets', required=True)
    parser.add_argument('--report-dir', required=True)
    args = parser.parse_args()
    root = Path(args.report_dir).resolve()
    root.mkdir(parents=True, exist_ok=False)
    trace = []
    launcher = str(Path(__file__).resolve().with_name('launch.sh'))
    async with stdio_client(StdioServerParameters(command=launcher, args=[])) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            (root / 'tool-catalog.json').write_text(tools.model_dump_json(indent=2))
            names = {tool.name for tool in tools.tools}
            assert names, 'MCP tools/list returned no discoverable tools'

            async def call(name, arguments, expect_error=False):
                response = await session.call_tool(name, arguments)
                payload = response.model_dump(mode='json', by_alias=True, exclude_none=True)
                index = len(trace)
                artifact = root / f'{index:02d}-{name}.json'
                artifact.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
                trace.append({'tool': name, 'arguments': arguments,
                              'isError': bool(response.isError), 'result_path': str(artifact)})
                if expect_error:
                    assert response.isError, (name, 'expected a format/validation error')
                    return None
                assert not response.isError, (name, response.content)
                if response.structuredContent is not None:
                    return response.structuredContent
                return json.loads(next(c.text for c in response.content if c.type == 'text'))

            identified = await call('rbx_asset_identify', {'input_path': args.assets, 'output_dir': str(root / 'normalized')})
            models = [item for item in identified['assets'] if item['kind'] == 'roblox_binary_model']
            assert models, 'This integration test requires at least one genuine captured Roblox model'
            nested = root / 'nested-input'
            nested.mkdir()
            shutil.copy2(models[0]['normalized_path'], nested / 'model.rbxm')
            nested_result = await call('rbx_asset_identify', {'input_path': str(nested), 'output_dir': str(nested / 'normalized')})
            assert nested_result['files_examined'] == 1, 'Generated outputs must not be re-ingested'
            decoded = []
            for model in models:
                doc = await call('rbx_binary_decode', {'input_path': model['normalized_path']})
                decoded.append(doc)
                await call('rbx_dom_weak_inspect', {'input_path': doc['output_path'], 'class_name': 'Keyframe', 'limit': 2})
                await call('rbx_dom_weak_inspect', {'input_path': doc['output_path'], 'class_name': 'Pose', 'property_name': 'CFrame', 'limit': 1})
            reflection = await call('rbx_reflection_lookup', {'class_name': 'Pose', 'property_name': 'CFrame'})
            await call('rbx_reflection_lookup', {'class_name': 'Keyframe', 'property_name': 'Time'})
            database = await call('rbx_reflection_database_info', {'class_prefix': 'Keyframe', 'limit': 10})
            examples = await call('rbx_types_validate', {})
            valid = await call('rbx_types_validate', {'value': examples['Vector3']})
            assert valid['variantType'] == 'Vector3'
            await call('rbx_types_validate', {'value': {'Vector3': [1, 2]}}, expect_error=True)
            original = models[0]['normalized_path']
            xml = await call('rbx_xml_encode', {'input_path': original})
            xml_doc = await call('rbx_xml_decode', {'input_path': xml['output_path']})
            binary = await call('rbx_binary_encode', {'input_path': xml['output_path']})
            for converted in [xml, xml_doc, binary]:
                assert converted['stats']['classes'] == decoded[0]['stats']['classes']
                assert converted['stats']['instanceCount'] == decoded[0]['stats']['instanceCount']
            await call('rbx_util_convert', {'input_path': original, 'output_format': 'rbxlx'})
            content_before = hashlib.sha256(Path(xml['output_path']).read_bytes()).hexdigest()
            await call('rbx_xml_encode', {'input_path': original, 'output_path': xml['output_path']}, expect_error=True)
            assert hashlib.sha256(Path(xml['output_path']).read_bytes()).hexdigest() == content_before
            wrong = next(item['normalized_path'] for item in identified['assets'] if item['kind'] != 'roblox_binary_model')
            await call('rbx_binary_decode', {'input_path': wrong}, expect_error=True)
            reflector = await call('rbx_reflector_generate', {'action': 'check'})
            lua = await call('rbx_dom_lua_prepare', {'output_dir': str(root / 'studio-module')})
            assert lua['executed_in_roblox'] is False
            assert Path(lua['module_sources']).joinpath('init.lua').exists()
    summary = {'status': 'passed', 'toolCount': len(names), 'mcpCalls': len(trace),
               'uniqueCapturedAssets': identified['files_examined'], 'formats': identified['formats'],
               'parsedModelCount': len(decoded), 'parsedInstances': sum(d['stats']['instanceCount'] for d in decoded),
               'models': decoded, 'database': database, 'propertyExample': reflection,
               'roundtripClassesAndCountsPreserved': True, 'existingOutputPreserved': True,
               'nestedOutputNotReingested': True,
               'wrongFormatRejected': True, 'invalidVariantRejected': True,
               'reflectorReadiness': reflector, 'studioGenerationExecuted': False,
               'luaBundlePreparedNotExecuted': True, 'trace': trace}
    (root / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps({k: summary[k] for k in ['status', 'toolCount', 'mcpCalls', 'uniqueCapturedAssets', 'formats', 'parsedModelCount', 'parsedInstances']}, ensure_ascii=False))


if __name__ == '__main__':
    asyncio.run(run())
