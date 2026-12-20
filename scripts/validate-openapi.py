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
TOKEN_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{3,7}(?![A-Za-z0-9])")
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


def load_spec(errors):
    try:
        text = SPEC.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"cannot read {SPEC.relative_to(ROOT)}: {exc}")
        return None
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        errors.append(f"invalid YAML: {exc}")
        return None
    if not isinstance(data, dict):
        errors.append("OpenAPI document must be a mapping")
        return None
    return data


def resolve_ref(document, ref):
    if not ref.startswith("#/"):
        return False
    node = document
    for raw_part in ref[2:].split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


def walk_refs(value, path="$"):
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if key == "$ref" and isinstance(child, str):
                yield child_path, child
            yield from walk_refs(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_refs(child, f"{path}[{index}]")


def validate_openapi(document, errors):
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
    paths = document.get("paths")
    if not isinstance(paths, dict) or not paths:
        errors.append("paths must be a non-empty mapping")
        return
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
                    if not isinstance(response, dict) or not response.get("description"):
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
    for ref_path, ref in walk_refs(document):
        if not resolve_ref(document, ref):
            errors.append(f"unresolvable $ref at {ref_path}: {ref}")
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


def privacy_scan(errors):
    skipped_dirs = {".git", ".venv", ".scratch", "node_modules", "dist", "build", "__pycache__"}
    patterns = [
        (LOCAL_PATH_RE, "local absolute user path"),
        (JWT_RE, "JWT-like credential"),
        (OSS_KEY_RE, "Aliyun access-key-like credential"),
    ]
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
            for line_number, line in enumerate(text.splitlines(), 1):
                for pattern, label in patterns:
                    if pattern.search(line):
                        errors.append(f"privacy scrub failed in {relative}:{line_number}: {label}")
                lowered = line.lower()
                if any(character.isdigit() for character in lowered):
                    for length, digests in FORBIDDEN_LITERAL_HASHES.items():
                        for index in range(0, len(lowered) - length + 1):
                            if hashlib.sha256(lowered[index:index + length].encode()).hexdigest() in digests:
                                errors.append(f"privacy scrub failed in {relative}:{line_number}: forbidden tenant string")
                    for match in TOKEN_CANDIDATE_RE.finditer(lowered):
                        token = match.group(0)
                        if hashlib.sha256(token.encode()).hexdigest() in FORBIDDEN_TOKEN_HASHES.get(len(token), set()):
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
