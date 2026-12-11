# Repository-to-tool mapping

Pinned upstream: [rojo-rbx/rbx-dom](https://github.com/rojo-rbx/rbx-dom/tree/dbec31dbe6de9bc7d2b6dd78c35bb67b9236ebda). Descriptions follow each component's declared responsibility; tools expose concrete operations rather than pretending every crate is an executable.

| Upstream component | MCP operations | Actual backend |
|---|---|---|
| Passive API capture | `roblox_api_capture` | Existing local WireGuard proxy; safe headers/query and sanitized JSON/form/text before persistence |
| API discovery/details/schema | `roblox_api_endpoints`, `roblox_api_detail`, `roblox_api_schema` | Paired request/response evidence, filters, flow IDs and observed field types; no API replay |
| `rbx_dom_weak`: weakly typed instances/properties | `rbx_dom_weak_inspect` | Decode through upstream libraries, query class/name/parent/children and tagged properties |
| `rbx_types`: shared Roblox values | `rbx_types_validate` | Real `Variant` deserialization, type identification and canonical serialization |
| `rbx_xml`: XML models/places | `rbx_xml_decode`, `rbx_xml_encode` | Real XML reader/writer, unknown-property preservation |
| `rbx_binary`: binary models/places | `rbx_binary_decode`, `rbx_binary_encode` | Real binary reader/writer with model chunk compression support |
| `rbx_reflection`: external class/property descriptions | `rbx_reflection_lookup` | Class inheritance, property descriptors, scriptability, serialization and defaults |
| `rbx_reflection_database`: bundled reflection data | `rbx_reflection_database_info` | Versioned bundled database, optional JSON export |
| `rbx_reflector`: generate reflection database | `rbx_reflector_generate` | Real upstream generator; Studio required; `check` does not start it |
| `rbx_util`: model conversion/debug utility | `rbx_util_convert` | Real upstream CLI; generated file is decoded again for verification |
| `rbx_dom_lua`: in-Roblox DOM/reflection mechanisms | `rbx_dom_lua_prepare` | Copies upstream modules and prepares a `readProperty` Studio example; execution requires a ModuleScript/runtime |
| Wrapper convenience | `rbx_asset_identify` | Signature identification and bounded outer gzip/Zstandard decompression |

`Property` means an instance attribute described by a class schema, with a typed value such as `Pose.CFrame`, `Pose.Weight` or `Keyframe.Time`. It is not the same as a network message field. Reflection describes the schema; the parsed model supplies actual instance values.

The included database currently targets an upstream Roblox release and may lag the installed client. Tool results return the actual database version. Never infer a full live scene or all game scripts from a few downloaded models.

Setup:

```sh
python3 scripts/bootstrap.py --with-reflector
codex mcp add roblox-dom -- /absolute/skill/path/scripts/launch.sh
claude mcp add --transport stdio --scope user roblox-dom -- /absolute/skill/path/scripts/launch.sh
```

The bootstrap downloads the pinned upstream source and builds real binaries. It does not edit shell profiles or store credentials. Studio generation is a separate operation and is not run during installation or normal model inspection.
