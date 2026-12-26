import contextlib
import hashlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "validate-openapi.py"
spec = importlib.util.spec_from_file_location("validate_openapi_script", MODULE_PATH)
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


def make_operation(operation_id, verification="static", security=None, response=None):
    operation = {
        "operationId": operation_id,
        "responses": {"200": response if response is not None else {"description": "Response."}},
        "x-grasp-verification": verification,
    }
    if security is not None:
        operation["security"] = security
    return operation


def valid_document():
    paths = {}
    operation_index = 0
    for path in sorted(validator.PORTAL_PATHS):
        paths[path] = {
            "servers": [{"url": "https://www.hhyunerp.com"}],
            "post": make_operation(f"portal{operation_index}", security=[]),
        }
        operation_index += 1
    for path in sorted(validator.LIVE_PATHS):
        paths[path] = {"get": make_operation(f"live{operation_index}", verification="live")}
        operation_index += 1
    filler_index = 0
    while len(paths) < 701:
        paths[f"/filler{filler_index}"] = {"get": make_operation(f"filler{filler_index}")}
        filler_index += 1
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Grasp Cloud ERP API (Unofficial)",
            "version": "11.26.2",
            "license": {"name": "MIT"},
        },
        "servers": [
            {"url": "https://{host}/hhyunerp"},
            {"url": "https://www.hhyunerp.com"},
        ],
        "security": [{"bearerAuth": []}],
        "components": {
            "securitySchemes": {
                "bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
            },
            "headers": {"RotatedAuthorization": {"description": "Rotated credential."}},
            "schemas": {name: {"type": "object"} for name in validator.REQUIRED_SCHEMAS},
        },
        "paths": paths,
    }


def filler_paths(document):
    return [path for path in document["paths"] if path.startswith("/filler")]


def validation_errors(document):
    errors = []
    validator.validate_openapi(document, errors)
    return errors


class ValidateOpenapiTest(unittest.TestCase):
    def test_valid_document_passes_and_main_prints_exact_success(self):
        document = valid_document()
        self.assertEqual([], validation_errors(document))
        stdout = io.StringIO()
        with mock.patch.object(validator, "load_spec", lambda errors: document), \
                mock.patch.object(validator, "privacy_scan", lambda errors: None), \
                contextlib.redirect_stdout(stdout):
            result = validator.main()
        self.assertEqual(0, result)
        self.assertEqual("openapi validation ok (701 paths, 701 operations); privacy scrub ok\n", stdout.getvalue())

    def test_uppercase_http_method_is_diagnostic(self):
        document = valid_document()
        path = filler_paths(document)[0]
        path_item = document["paths"][path]
        path_item["GET"] = path_item.pop("get")
        self.assertIn(f"HTTP method must be lowercase: {path}:GET", validation_errors(document))

    def test_duplicate_operation_id_is_diagnostic(self):
        document = valid_document()
        first, second = filler_paths(document)[:2]
        document["paths"][first]["get"]["operationId"] = "duplicated"
        document["paths"][second]["get"]["operationId"] = "duplicated"
        expected = f"duplicate operationId duplicated: GET {first} and GET {second}"
        self.assertIn(expected, validation_errors(document))

    def test_broken_ref_is_diagnostic(self):
        document = valid_document()
        ref = "#/components/schemas/Missing"
        document["bad"] = {"$ref": ref}
        self.assertEqual([f"unresolvable $ref at $.bad.$ref: {ref}"], validation_errors(document))

    def test_response_ref_accepts_target_or_sibling_description(self):
        document = valid_document()
        document["components"]["responses"] = {
            "Described": {"description": "Referenced response."},
            "Empty": {},
        }
        operation = document["paths"][filler_paths(document)[0]]["get"]
        operation["responses"] = {
            "200": {"$ref": "#/components/responses/Described"},
            "201": {"$ref": "#/components/responses/Empty", "description": "Sibling response."},
        }
        self.assertEqual([], validation_errors(document))

    def test_response_ref_without_any_description_is_diagnostic(self):
        document = valid_document()
        document["components"]["responses"] = {"Empty": {}}
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/responses/Empty"}
        self.assertIn(f"response must have a description: GET {path} 200", validation_errors(document))

    def test_response_ref_rejects_non_response_target_with_description(self):
        document = valid_document()
        document["info"]["description"] = "API overview."
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/info"}
        self.assertIn(f"response must have a description: GET {path} 200", validation_errors(document))

    def test_response_ref_rejects_non_response_target_with_sibling_description(self):
        document = valid_document()
        document["info"]["description"] = "API overview."
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/info", "description": "Sibling response."}
        self.assertIn(f"response must have a description: GET {path} 200", validation_errors(document))

    def test_response_ref_follows_reference_chains(self):
        document = valid_document()
        document["components"]["responses"] = {
            "Alias": {"$ref": "#/components/responses/Described"},
            "Described": {"description": "Referenced response."},
        }
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/responses/Alias"}
        self.assertEqual([], validation_errors(document))

    def test_response_ref_uses_alias_description(self):
        document = valid_document()
        document["components"]["responses"] = {
            "Alias": {"$ref": "#/components/responses/Base", "description": "Alias response."},
            "Base": {"description": ""},
        }
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/responses/Alias"}
        self.assertEqual([], validation_errors(document))

    def test_response_ref_rejects_schema_target_in_chain(self):
        document = valid_document()
        document["components"]["responses"] = {"Alias": {"$ref": "#/components/schemas/Annotation"}}
        document["components"]["schemas"]["Annotation"] = {"description": "Schema annotation."}
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/responses/Alias"}
        self.assertIn(f"response must have a description: GET {path} 200", validation_errors(document))

    def test_response_ref_accepts_inline_response_position(self):
        document = valid_document()
        source_path, target_path = filler_paths(document)[:2]
        escaped_path = target_path.replace("~", "~0").replace("/", "~1")
        ref = f"#/paths/{escaped_path}/get/responses/200"
        document["paths"][source_path]["get"]["responses"]["200"] = {"$ref": ref}
        self.assertEqual([], validation_errors(document))

    def test_response_ref_accepts_response_stored_in_extension(self):
        document = valid_document()
        document["x-shared-response"] = {"description": "Shared response."}
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/x-shared-response"}
        self.assertEqual([], validation_errors(document))

    def test_response_ref_accepts_reusable_response_named_items(self):
        document = valid_document()
        document["components"]["responses"] = {"items": {"description": "List of items."}}
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/responses/items"}
        self.assertEqual([], validation_errors(document))

    def test_response_ref_rejects_parameter_schema_behind_extension_like_name(self):
        document = valid_document()
        document["components"]["responses"] = {
            "Alias": {"$ref": "#/components/parameters/x-filter/schema", "description": "Alias response."},
        }
        document["components"]["parameters"] = {"x-filter": {"schema": {}}}
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/responses/Alias"}
        self.assertIn(f"response must have a description: GET {path} 200", validation_errors(document))

    def test_response_ref_rejects_parameter_schema_in_component_named_responses(self):
        document = valid_document()
        document["components"]["parameters"] = {"responses": {"schema": {"description": "Query filter."}}}
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/parameters/responses/schema"}
        self.assertIn(f"response must have a description: GET {path} 200", validation_errors(document))

    def test_response_ref_rejects_response_map_embedded_in_example_payload(self):
        document = valid_document()
        document["components"]["examples"] = {
            "Payload": {"value": {"responses": {"200": {"description": "Example payload."}}}},
        }
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/examples/Payload/value/responses/200"}
        self.assertIn(f"response must have a description: GET {path} 200", validation_errors(document))

    def test_response_ref_accepts_extension_on_component_named_headers(self):
        document = valid_document()
        document["components"]["responses"] = {
            "headers": {"x-shared-response": {"description": "Shared response."}},
        }
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/responses/headers/x-shared-response"}
        self.assertEqual([], validation_errors(document))

    def test_response_ref_cycle_is_diagnostic(self):
        document = valid_document()
        document["components"]["responses"] = {
            "First": {"$ref": "#/components/responses/Second"},
            "Second": {"$ref": "#/components/responses/First"},
        }
        path = filler_paths(document)[0]
        document["paths"][path]["get"]["responses"]["200"] = {"$ref": "#/components/responses/First"}
        self.assertIn(f"response must have a description: GET {path} 200", validation_errors(document))


class PrivacyScanTest(unittest.TestCase):
    def scan(self, root):
        errors = []
        with mock.patch.object(validator, "ROOT", root):
            validator.privacy_scan(errors)
        return errors

    def test_clean_tree_and_skipped_dirs_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "notes.txt").write_text("ordinary version 12345\n", encoding="utf-8")
            skipped = root / "node_modules"
            skipped.mkdir()
            local_value = "/ho" + "me/" + "alice" + "/"
            (skipped / "ignored.txt").write_text(local_value + "\n", encoding="utf-8")
            self.assertEqual([], self.scan(root))

    def test_regex_credentials_are_reported_with_file_and_line(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            local_value = "/ho" + "me/" + "alice" + "/"
            jwt_value = "eyJ" + "abcdefgh" + "." + "abcdefgh" + "." + "abcdefgh"
            oss_value = "LT" + "AI" + "123456789012"
            (root / "bad.txt").write_text(
                f"prefix {local_value}suffix\n{jwt_value}\n{oss_value}\n",
                encoding="utf-8",
            )
            self.assertEqual([
                "privacy scrub failed in bad.txt:1: local absolute user path",
                "privacy scrub failed in bad.txt:2: JWT-like credential",
                "privacy scrub failed in bad.txt:3: Aliyun access-key-like credential",
            ], self.scan(root))

    def test_forbidden_literal_and_token_digests_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            literal = "tenant" + "123456"
            token = "db" + "1234"
            (root / "tenant.txt").write_text(f"prefix {literal} suffix\nid={token};\n", encoding="utf-8")

            literal_digests = dict(validator.FORBIDDEN_LITERAL_DIGESTS)
            literal_digest = hashlib.sha256(literal.encode()).digest()
            literal_digests[len(literal)] = frozenset(set(literal_digests.get(len(literal), ())) | {literal_digest})
            token_digests = dict(validator.FORBIDDEN_TOKEN_DIGESTS)
            token_digest = hashlib.sha256(token.encode()).digest()
            token_digests[len(token)] = frozenset(set(token_digests.get(len(token), ())) | {token_digest})

            with mock.patch.object(validator, "FORBIDDEN_LITERAL_DIGESTS", literal_digests), \
                    mock.patch.object(validator, "FORBIDDEN_TOKEN_DIGESTS", token_digests):
                errors = self.scan(root)
            self.assertEqual([
                "privacy scrub failed in tenant.txt:1: forbidden tenant string",
                "privacy scrub failed in tenant.txt:2: forbidden tenant-specific value",
            ], errors)


if __name__ == "__main__":
    unittest.main()
