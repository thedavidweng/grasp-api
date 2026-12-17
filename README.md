# grasp-api

Unofficial SDKs and OpenAPI 3.1 specification for Grasp Cloud ERP (管家婆云辉煌).

## API specification

The canonical contract is [`openapi/openapi.yaml`](openapi/openapi.yaml). It describes the portal login API, the ERP REST JSON API, the universal pager protocol, bill detail access, server-side Excel export, and object-storage STS attachment access.

Each operation carries a verification badge:

- `x-grasp-verification: live` — verified against the live web ERP API with a read-only request.
- `x-grasp-verification: static` — harvested from frontend bundles; verify parameters and side effects in a test tenant before production use.

## Authentication

Password login posts form data to `https://www.hhyunerp.com/Account/UserLogin`. The portal expects the password as a lowercase SHA-1 hex digest. A successful response returns `Authorization` directly; no separate token exchange exists.

The ERP API uses that value as an HS256 bearer JWT. The token contains tenant and user claims such as `dbname` (for example, `example_db`). Treat it as a full credential.

Authenticated ERP responses can return a replacement `Authorization` response header. Persist that rotated value after every response. There is no separate refresh endpoint. Cookies are not required for the ERP JSON API.

## Universal pager

Most grids use `POST .../getPagerData` with `first`, `count`, `pagerQuery`, `expandParams`, `pageId`, and `gridId`. `first` is the zero-based row offset. Live verification confirms that `count: -1` or `count: 0` requests all rows; prefer bounded pages in production integrations.

Master data uses `/baseinfo/getPagerData`; voucher history uses `/course/manage/report/getPagerData`; report endpoints follow the same envelope.

## Bulk export and attachments

`GET /export/accessibility/businessBillExport/exportExcel` generates a server-side Microsoft Excel workbook for a bounded business-bill date range.

`POST /downLoad/getStsToken` issues temporary object-storage credentials for tenant attachment and image objects. Treat STS responses as secrets and scope their use to intended objects.

## SDK generation

Install an OpenAPI Generator CLI distribution, then generate a client:

```sh
openapi-generator-cli generate -i openapi/openapi.yaml -g typescript-fetch -o sdks/typescript
openapi-generator-cli generate -i openapi/openapi.yaml -g go -o sdks/go
openapi-generator-cli generate -i openapi/openapi.yaml -g python -o sdks/python
```

Review generated clients before publishing them. Statically harvested operations intentionally carry generic request and response schemas.

## Development

```sh
mise trust
mise install
mise run gate
```

The gate checks repository conventions, validates the OpenAPI document and references, and scans the repository for tenant-specific data, credentials, and machine-specific paths.

## Disclaimer

This is an unofficial, independently maintained specification. It is not endorsed, supported, or published by the Grasp Cloud ERP vendor. Endpoint behavior can change without notice; verify write operations in a test tenant before production use.
