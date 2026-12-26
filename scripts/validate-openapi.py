#!/usr/bin/env python3
import hashlib
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "openapi" / "openapi.yaml"
METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
PATH_RE = re.compile(r"^/[A-Za-z0-9._~/%_-]+$")
RESPONSE_RE = re.compile(r"^[1-5](?:\d{2}|XX)$")
LOCAL_PATH_RE = re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+/")
JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
OSS_KEY_RE = re.compile(r"LTAI[A-Za-z0-9]{12,}")
PRIVACY_RE = re.compile(rf"(?:{LOCAL_PATH_RE.pattern})|(?:{JWT_RE.pattern})|(?:{OSS_KEY_RE.pattern})")
DIGIT_RE = re.compile(r"\d")
FORBIDDEN_LITERAL_HASHES = {
    12: {"7b721423d67be961eaad6b9c084b52f5a385485d69e06e8fbae5225bf0049154"},
    8: {
        "90c12c7eaf6541d87d00764e07985d839de5fad2a95e3aeee5b7e9f6b7c359c9",
        "e8a3b6637bc74e38ccb08c145b214e4b3bc830698efcef76c44f849bf79d6e7e",
        "2603871a2a0946eb101ba67729cb6264f8f8276b8c9c9e4704f529bdf36e1d9a",
    },
}
FORBIDDEN_TOKEN_HASHES = {
    4: {"23d5e75ed459df4b4ad85433dee7dce2912861cb76bad517e9cdddb39277aa71"},
    3: {
        "8d1ede4f889e0ed6f0823d8c1821905b9de37a0f851dc270df0dbf72b3c93641",
        "d80eae6e96d148b3b2abbbc6760077b66c4ea071f847dab573d507a32c4d99a5",
    },
    7: {"63672b988d85fbe4f42c10e143e0b46e61307e96ef2c4301fc1acfdfd50c9c00"},
    6: {"3354e61eaaeb40e75f2d174681c276f1cc24c99e071822fc22db5b77b5556eba"},
}
FORBIDDEN_LITERAL_DIGESTS = {
    length: frozenset(bytes.fromhex(digest) for digest in digests)
    for length, digests in FORBIDDEN_LITERAL_HASHES.items()
}
FORBIDDEN_TOKEN_DIGESTS = {
    length: frozenset(bytes.fromhex(digest) for digest in digests)
    for length, digests in FORBIDDEN_TOKEN_HASHES.items()
}
TOKEN_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{3,7}(?![A-Za-z0-9])")
TOKEN_CANDIDATE_BYTES_RE = re.compile(rb"(?<![A-Za-z0-9])[A-Za-z0-9]{3,7}(?![A-Za-z0-9])")
REQUIRED_SCHEMAS = {
    "ApiEnvelope", "ErrorEnvelope", "PagerRequest", "PagerPageId", "PagerQuery", "PagerResponse",
    "BaseInfoMode", "VchType", "BaseInfoItem", "StockItem", "VoucherHeader", "BillInitRequest",
    "BillDetailResponse", "BillLineItem", "StsTokenResponse", "UserLoginRequest", "UserLoginResponse",
    "OnlineMainInitResponse",
}
PORTAL_PATHS = {"/Account/UserLogin", "/Account/SendMobileVerify", "/Account/UserMobileLogin", "/Account/ChangePass"}
LIVE_PATHS = {
    "/online/initOnlineMain", "/onlineNav/getMainNavData", "/online/getGraspVersionInfo", "/online/getMessageCount",
    "/online/checkBrowser", "/baseinfo/getPagerData", "/baseinfo/treedata", "/baseinfo/jsGetCache",
    "/report/pkuCunListPtype/getPagerData", "/course/manage/report/getPagerData", "/goodspage/init",
    "/reportCommon/getBillPreInfoByVchCode", "/expensebill/getJieOneGathering", "/report/detailCollectPType/getPagerData",
    "/report/finance/accountWLDZBType/getPagerData", "/report/finance/accountcashbank/getPagerData",
    "/report/operationOverview/operationOverviewInit", "/export/accessibility/businessBillExport/initExpImportData",
    "/export/accessibility/businessBillExport/exportExcel", "/downLoad/getStsToken", "/auth/getAiInfo",
}
UNRESOLVABLE_REF = object()
REF_RESOLUTION_CACHES = {}


def load_spec(errors):
    try:
        text = SPEC.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"cannot read {SPEC.relative_to(ROOT)}: {exc}")
        return None
    try:
        data = yaml.load(text, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    except yaml.YAMLError as exc:
        errors.append(f"invalid YAML: {exc}")
        return None
    if not isinstance(data, dict):
        errors.append("OpenAPI document must be a mapping")
        return None
    return data


def _ref_cache(document):
    key = id(document)
    entry = REF_RESOLUTION_CACHES.get(key)
    if entry is None or entry[0] is not document:
        entry = (document, {})
        REF_RESOLUTION_CACHES[key] = entry
    return entry[1]


def _resolve_ref_node(document, ref):
    cache = _ref_cache(document)
    if ref in cache:
        return cache[ref]
    resolved = UNRESOLVABLE_REF
    if ref.startswith("#/"):
        node = document
        for raw_part in ref[2:].split("/"):
            part = raw_part.replace("~1", "/").replace("~0", "~")
            if not isinstance(node, dict) or part not in node:
                node = UNRESOLVABLE_REF
                break
            node = node[part]
        resolved = node
    cache[ref] = resolved
    return resolved


def _resolve_ref_target(document, ref):
    resolved = _resolve_ref_node(document, ref)
    if resolved is UNRESOLVABLE_REF:
        return None
    return resolved


def resolve_ref(document, ref):
    return _resolve_ref_node(document, ref) is not UNRESOLVABLE_REF


def walk_refs(value, path="$"):
    refs = []

    def walk(node, node_path):
        if isinstance(node, dict):
            for key, child in node.items():
                child_path = f"{node_path}.{key}"
                if key == "$ref" and isinstance(child, str):
                    refs.append((child_path, child))
                if isinstance(child, (dict, list)):
                    walk(child, child_path)
        elif isinstance(node, list):
            for index, child in enumerate(node):
                if isinstance(child, (dict, list)):
                    walk(child, f"{node_path}[{index}]")

    walk(value, path)
    yield from refs


def _validate_metadata(document, errors):
    if document.get("openapi") != "3.1.0":
        errors.append("openapi must be exactly 3.1.0")
    info = document.get("info")
    if not isinstance(info, dict):
        errors.append("info must be a mapping")
    else:
        if info.get("title") != "Grasp Cloud ERP API (Unofficial)":
            errors.append("unexpected info.title")
        if info.get("version") != "11.26.2":
            errors.append("info.version must be 11.26.2")
        if not isinstance(info.get("license"), dict) or info["license"].get("name") != "MIT":
            errors.append("info.license.name must be MIT")
    servers = document.get("servers")
    if not isinstance(servers, list) or len(servers) < 2:
        errors.append("servers must contain ERP and portal servers")
    else:
        if servers[0].get("url") != "https://{host}/hhyunerp":
            errors.append("first server must be https://{host}/hhyunerp")
        if servers[1].get("url") != "https://www.hhyunerp.com":
            errors.append("second server must be https://www.hhyunerp.com")
    if document.get("security") != [{"bearerAuth": []}]:
        errors.append("root security must require bearerAuth")


def _validate_components(document, errors):
    components = document.get("components")
    if not isinstance(components, dict):
        errors.append("components must be a mapping")
        components = {}
    security_schemes = components.get("securitySchemes", {})
    bearer = security_schemes.get("bearerAuth", {})
    if bearer.get("type") != "http" or bearer.get("scheme") != "bearer" or bearer.get("bearerFormat") != "JWT":
        errors.append("components.securitySchemes.bearerAuth must be an HTTP bearer JWT scheme")
    if "RotatedAuthorization" not in components.get("headers", {}):
        errors.append("components.headers.RotatedAuthorization is required")
    schemas = components.get("schemas", {})
    missing_schemas = sorted(REQUIRED_SCHEMAS - set(schemas))
    if missing_schemas:
        errors.append("missing schemas: " + ", ".join(missing_schemas))
    return components


def _ref_parts(ref):
    if not ref.startswith("#/"):
        return []
    return [part.replace("~1", "/").replace("~0", "~") for part in ref[2:].split("/")]


OBJECT_FIELDS = {
    "openapi": {
        "info": "info",
        "servers": "server_list",
        "paths": "paths",
        "webhooks": "webhooks_map",
        "components": "components",
        "security": "security_list",
        "tags": "tag_list",
        "externalDocs": "external_docs",
    },
    "info": {"contact": "contact", "license": "license"},
    "contact": {},
    "license": {},
    "server": {"variables": "server_variable_map"},
    "server_variable": {},
    "external_docs": {},
    "tag": {},
    "path_item": {
        "get": "operation",
        "put": "operation",
        "post": "operation",
        "delete": "operation",
        "options": "operation",
        "head": "operation",
        "patch": "operation",
        "trace": "operation",
        "servers": "server_list",
        "parameters": "parameter_list",
    },
    "operation": {
        "externalDocs": "external_docs",
        "parameters": "parameter_list",
        "requestBody": "request_body",
        "responses": "responses",
        "callbacks": "callback_map",
        "security": "security_list",
        "servers": "server_list",
    },
    "components": {
        "schemas": "schema_map",
        "responses": "response_map",
        "parameters": "parameter_map",
        "examples": "example_map",
        "requestBodies": "request_body_map",
        "headers": "header_map",
        "securitySchemes": "security_scheme_map",
        "links": "link_map",
        "callbacks": "callback_component_map",
        "pathItems": "path_item_map",
    },
    "parameter": {"schema": "schema", "examples": "example_map", "content": "media_type_map"},
    "header": {"schema": "schema", "examples": "example_map", "content": "media_type_map"},
    "request_body": {"content": "media_type_map"},
    "media_type": {"schema": "schema", "examples": "example_map", "encoding": "encoding_map"},
    "encoding": {"headers": "header_map"},
    "response": {"headers": "header_map", "content": "media_type_map", "links": "link_map"},
    "example": {},
    "link": {"parameters": "link_parameter_map", "server": "server"},
    "security_scheme": {"flows": "oauth_flows"},
    "oauth_flows": {
        "implicit": "oauth_flow",
        "password": "oauth_flow",
        "clientCredentials": "oauth_flow",
        "authorizationCode": "oauth_flow",
    },
    "oauth_flow": {"scopes": "scope_map"},
    "discriminator": {"mapping": "scalar_map"},
    "xml": {},
    "schema": {
        "$defs": "schema_map",
        "properties": "schema_map",
        "patternProperties": "schema_map",
        "dependentSchemas": "schema_map",
        "items": "schema",
        "prefixItems": "schema_list",
        "contains": "schema",
        "additionalProperties": "schema",
        "unevaluatedItems": "schema",
        "unevaluatedProperties": "schema",
        "propertyNames": "schema",
        "if": "schema",
        "then": "schema",
        "else": "schema",
        "not": "schema",
        "allOf": "schema_list",
        "anyOf": "schema_list",
        "oneOf": "schema_list",
        "contentSchema": "schema",
        "discriminator": "discriminator",
        "xml": "xml",
        "externalDocs": "external_docs",
    },
}

MAP_VALUES = {
    "webhooks_map": "path_item",
    "server_variable_map": "server_variable",
    "schema_map": "schema",
    "response_map": "response",
    "parameter_map": "parameter",
    "example_map": "example",
    "request_body_map": "request_body",
    "header_map": "header",
    "security_scheme_map": "security_scheme",
    "link_map": "link",
    "callback_component_map": "callback",
    "path_item_map": "path_item",
    "callback_map": "callback",
    "media_type_map": "media_type",
    "encoding_map": "encoding",
    "link_parameter_map": "other",
    "scalar_map": "other",
    "scope_map": "other",
}

LIST_VALUES = {
    "server_list": "server",
    "parameter_list": "parameter",
    "security_list": "other",
    "tag_list": "tag",
    "schema_list": "schema",
}


def _advance_ref_context(context, part):
    if context in {"extension", "other"}:
        return context
    if context in MAP_VALUES:
        return MAP_VALUES[context]
    if context in LIST_VALUES:
        return LIST_VALUES[context]
    if context == "paths":
        if part.startswith("/"):
            return "path_item"
        if part.startswith("x-"):
            return "extension"
        return "other"
    if context == "responses":
        if part.startswith("x-"):
            return "extension"
        return "response"
    if context == "callback":
        if part.startswith("x-"):
            return "extension"
        return "path_item"
    fields = OBJECT_FIELDS.get(context)
    if fields is None:
        return "other"
    if part in fields:
        return fields[part]
    if part.startswith("x-"):
        return "extension"
    return "other"


def _ref_context(ref):
    context = "openapi"
    for part in _ref_parts(ref):
        context = _advance_ref_context(context, part)
    return context


def _is_response_ref(ref):
    return _ref_context(ref) in {"response", "extension"}


def _resolve_response_target(document, ref):
    seen_refs = set()
    current_ref = ref
    description = None
    while current_ref not in seen_refs:
        seen_refs.add(current_ref)
        if not _is_response_ref(current_ref):
            return None, None
        target = _resolve_ref_target(document, current_ref)
        if not isinstance(target, dict):
            return None, None
        if description is None and target.get("description"):
            description = target["description"]
        target_ref = target.get("$ref")
        if not isinstance(target_ref, str):
            return target, description
        current_ref = target_ref
    return None, None


def _is_response_object(value):
    if not isinstance(value, dict):
        return False
    return all(
        isinstance(key, str) and (key in {"description", "headers", "content", "links"} or key.startswith("x-"))
        for key in value
    )


def _response_has_description(document, response):
    if not isinstance(response, dict):
        return False
    has_description = bool(response.get("description"))
    ref = response.get("$ref")
    if not isinstance(ref, str):
        return has_description
    target, target_description = _resolve_response_target(document, ref)
    if not _is_response_object(target):
        return False
    return has_description or bool(target_description)


def _validate_paths_and_operations(document, paths, errors):
    tags = {tag.get("name") for tag in document.get("tags", []) if isinstance(tag, dict)}
    operation_ids = {}
    operation_count = 0
    for path, path_item in paths.items():
        if not isinstance(path, str) or not path.startswith("/") or "?" in path or "#" in path or "{" in path or "}" in path or "//" in path or not PATH_RE.fullmatch(path):
            errors.append(f"malformed path key: {path!r}")
        if len(path) > 1 and path.endswith("/"):
            errors.append(f"path must not end in slash: {path}")
        if not isinstance(path_item, dict):
            errors.append(f"path item must be a mapping: {path}")
            continue
        for key, operation in path_item.items():
            if key not in METHODS:
                if isinstance(key, str) and key.lower() in METHODS:
                    errors.append(f"HTTP method must be lowercase: {path}:{key}")
                elif key not in {"servers", "parameters", "summary", "description", "$ref"}:
                    errors.append(f"invalid path-item member {path}:{key}")
                continue
            operation_count += 1
            if not isinstance(operation, dict):
                errors.append(f"operation must be a mapping: {path}:{key}")
                continue
            operation_id = operation.get("operationId")
            if not isinstance(operation_id, str) or not operation_id.strip():
                errors.append(f"missing operationId: {path}:{key}")
            elif operation_id in operation_ids:
                errors.append(f"duplicate operationId {operation_id}: {operation_ids[operation_id]} and {key.upper()} {path}")
            else:
                operation_ids[operation_id] = f"{key.upper()} {path}"
            if not isinstance(operation.get("responses"), dict) or not operation["responses"]:
                errors.append(f"operation must define responses: {key.upper()} {path}")
            else:
                for status, response in operation["responses"].items():
                    if status != "default" and not RESPONSE_RE.fullmatch(str(status)):
                        errors.append(f"invalid response status {status!r}: {key.upper()} {path}")
                    if not _response_has_description(document, response):
                        errors.append(f"response must have a description: {key.upper()} {path} {status}")
            verification = operation.get("x-grasp-verification")
            if verification not in {"live", "static"}:
                errors.append(f"x-grasp-verification must be live or static: {key.upper()} {path}")
            for tag in operation.get("tags", []):
                if tags and tag not in tags:
                    errors.append(f"operation uses undeclared tag {tag!r}: {key.upper()} {path}")
            if path in PORTAL_PATHS:
                if operation.get("security") != []:
                    errors.append(f"portal operation must disable bearer security: {key.upper()} {path}")
                if not any(server.get("url") == "https://www.hhyunerp.com" for server in path_item.get("servers", []) if isinstance(server, dict)):
                    errors.append(f"portal path must override server: {path}")
            elif operation.get("security") == []:
                errors.append(f"ERP operation unexpectedly disables bearer security: {key.upper()} {path}")
    return operation_count


def _validate_refs(document, errors):
    for ref_path, ref in walk_refs(document):
        if not resolve_ref(document, ref):
            errors.append(f"unresolvable $ref at {ref_path}: {ref}")


def _validate_required_coverage(paths, operation_count, errors):
    for path in sorted(PORTAL_PATHS):
        if path not in paths or "post" not in paths.get(path, {}):
            errors.append(f"missing portal POST endpoint: {path}")
    for path in sorted(LIVE_PATHS):
        item = paths.get(path)
        if not isinstance(item, dict):
            errors.append(f"missing live endpoint: {path}")
            continue
        operations = [operation for key, operation in item.items() if key in METHODS and isinstance(operation, dict)]
        if not operations or not any(operation.get("x-grasp-verification") == "live" for operation in operations):
            errors.append(f"live endpoint missing x-grasp-verification live: {path}")
    if operation_count < 700:
        errors.append(f"expected at least 700 operations, found {operation_count}")


def validate_openapi(document, errors):
    _validate_metadata(document, errors)
    _validate_components(document, errors)
    paths = document.get("paths")
    if not isinstance(paths, dict) or not paths:
        errors.append("paths must be a non-empty mapping")
        return
    operation_count = _validate_paths_and_operations(document, paths, errors)
    _validate_refs(document, errors)
    _validate_required_coverage(paths, operation_count, errors)


def privacy_scan(errors):
    skipped_dirs = {".git", ".venv", ".scratch", "node_modules", "dist", "build", "__pycache__"}
    patterns = [
        (LOCAL_PATH_RE, "local absolute user path"),
        (JWT_RE, "JWT-like credential"),
        (OSS_KEY_RE, "Aliyun access-key-like credential"),
    ]
    line_scan_cache = {}
    lowered_line_scan_cache = {}
    substring_caches = {length: {} for length in FORBIDDEN_LITERAL_DIGESTS}
    token_cache = {}
    sha256 = hashlib.sha256
    digit_search = DIGIT_RE.search
    token_finditer = TOKEN_CANDIDATE_RE.finditer
    token_bytes_finditer = TOKEN_CANDIDATE_BYTES_RE.finditer
    for directory, dirnames, filenames in ROOT.walk():
        dirnames[:] = sorted(name for name in dirnames if name not in skipped_dirs)
        if any(part in skipped_dirs for part in directory.relative_to(ROOT).parts):
            continue
        for filename in sorted(filenames):
            path = directory / filename
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            relative = path.relative_to(ROOT)
            lines = text.splitlines()
            privacy_lines = {}
            if PRIVACY_RE.search(text):
                for line_number, line in enumerate(lines, 1):
                    labels = tuple(label for pattern, label in patterns if pattern.search(line))
                    if labels:
                        privacy_lines[line_number] = labels
            has_forbidden_matches = bool(privacy_lines)
            for line in set(lines):
                scan_result = line_scan_cache.get(line)
                if scan_result is None:
                    lowered = line.lower()
                    scan_result = lowered_line_scan_cache.get(lowered)
                    if scan_result is None:
                        literal_count = 0
                        token_count = 0
                        if digit_search(lowered):
                            ascii_line = lowered.isascii()
                            if ascii_line:
                                lowered_bytes = lowered.encode()
                            for length, digests in FORBIDDEN_LITERAL_DIGESTS.items():
                                substring_cache = substring_caches[length]
                                substring_cache_get = substring_cache.get
                                for index in range(0, len(lowered) - length + 1):
                                    if ascii_line:
                                        substring = lowered_bytes[index:index + length]
                                    else:
                                        substring = lowered[index:index + length]
                                    substring_hit = substring_cache_get(substring)
                                    if substring_hit is None:
                                        if ascii_line:
                                            substring_hit = sha256(substring).digest() in digests
                                        else:
                                            substring_hit = sha256(substring.encode()).digest() in digests
                                        substring_cache[substring] = substring_hit
                                    if substring_hit:
                                        literal_count += 1
                            token_cache_get = token_cache.get
                            if ascii_line:
                                token_matches = token_bytes_finditer(lowered_bytes)
                            else:
                                token_matches = token_finditer(lowered)
                            for match in token_matches:
                                token = match.group(0)
                                token_hit = token_cache_get(token)
                                if token_hit is None:
                                    if ascii_line:
                                        token_bytes = token
                                    else:
                                        token_bytes = token.encode()
                                    token_hit = sha256(token_bytes).digest() in FORBIDDEN_TOKEN_DIGESTS.get(len(token), frozenset())
                                    token_cache[token] = token_hit
                                if token_hit:
                                    token_count += 1
                        scan_result = (literal_count, token_count)
                        lowered_line_scan_cache[lowered] = scan_result
                    line_scan_cache[line] = scan_result
                if scan_result != (0, 0):
                    has_forbidden_matches = True
            if not has_forbidden_matches:
                continue
            for line_number, line in enumerate(lines, 1):
                for label in privacy_lines.get(line_number, ()):
                    errors.append(f"privacy scrub failed in {relative}:{line_number}: {label}")
                literal_count, token_count = line_scan_cache[line]
                for _ in range(literal_count):
                    errors.append(f"privacy scrub failed in {relative}:{line_number}: forbidden tenant string")
                for _ in range(token_count):
                    errors.append(f"privacy scrub failed in {relative}:{line_number}: forbidden tenant-specific value")


def main():
    errors = []
    document = load_spec(errors)
    if document is not None:
        validate_openapi(document, errors)
    privacy_scan(errors)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    operations = sum(1 for item in document["paths"].values() for key in item if key in METHODS)
    print(f"openapi validation ok ({len(document['paths'])} paths, {operations} operations); privacy scrub ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
