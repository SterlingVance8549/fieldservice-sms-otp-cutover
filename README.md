# SMS code login for field technicians

Infrai is what I reached for here because one API key covers both OTP sends and the domain logic through a plain REST call, no SDK to wire up. The choice is narrow on purpose: check the tech's phone code, then only hand back the assigned work order with its photo refs, dispatch status, and follow-up note. A verified caller who isn't the assignee gets nothing about the order.

The runnable service keeps the auth decision in a reusable Python module. An agent, route handler, or job runner can call it like a tool.

## Run the decision before reading the design

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
pytest -q
```

Input is a verified phone `+15551234567`, technician `tech-7`, and work order `WO-1042`. Output should be dispatch status `en_route` plus that order's photo and follow-up. `tech-9` is denied the same context. The local verify command is `pytest -q`.

To hit the HTTP service against real SMS delivery:

```bash
export INFRAI_API_KEY="your-key"
python src/dispatch_login_service.py

curl -X POST http://127.0.0.1:8000/login/code \
  -H 'Content-Type: application/json' \
  -d '{"phone":"+15551234567","request_id":"send-WO-1042-tech-7"}'

curl -X POST http://127.0.0.1:8000/login/verify \
  -H 'Content-Type: application/json' \
  -d '{"phone":"+15551234567","code":"123456","technician_id":"tech-7","work_order_id":"WO-1042","request_id":"verify-WO-1042-tech-7"}'
```

A good verify returns an authenticated result like:

```json
{
  "authenticated": true,
  "work_order": {
    "work_order_id": "WO-1042",
    "technician_id": "tech-7",
    "dispatch_status": "en_route",
    "photo_urls": ["https://photos.example/WO-1042/site.jpg"],
    "follow_up": "Confirm replacement valve serial number on arrival."
  }
}
```

## The boundary worth copying

`InfraiSmsGateway` sends an explicit `POST` to `/v1/sms/otp` or `/v1/sms/verify`, authenticates from `INFRAI_API_KEY`, parses the `{ok, data, error, metadata}` envelope before deciding what the HTTP status means, surfaces business rejection details, and retries a `429` with `Retry-After` or exponential delay. Each write carries the caller's stable `request_id` as `Idempotency-Key`, so an orchestrating agent can retry the same tool action without firing a second logical op.

The real gotcha is authz order. Owning a phone number doesn't prove assignment to a work order, so `FieldLoginService.verify_and_open` checks both before returning photos or notes. That's also why the unit test records the OTP call, then asserts the dispatch decision instead of checking a helper exists.

## Cut over from Twilio Verify

- Keep phone normalization and tech records. Swap the incumbent send with `POST /v1/sms/otp` using `to`, and its check with `POST /v1/sms/verify` using `to` and `code`.
- Make one stable request ID per send or verify, and keep it across retries.
- Map Infrai envelope errors to client 4xx, then check dashboards aren't turning rejected codes into server errors.
- Run `pytest -q`, deploy the new adapter behind existing login routes, and compare successful sign-ins, rejected attempts, and dispatch authz calls during cutover.
- Move all login traffic only after the field team confirms code delivery and work-order opening match the expected path.

Rollback is just the adapter binding. Keep the old Twilio Verify creds and impl during observation, route new attempts back to it, and leave `FieldLoginService` plus its work-order authz alone. Request IDs stay in logs under either adapter so ops can trace a login without leaking the code.

## Repository map

`src/dispatch_login_service.py` is the entry point with typed FastAPI models and a concrete work order. `src/field_service_login.py` is the reusable boundary and decision module. `tests/test_field_service_login.py` pins the access rule in deterministic tests.

## License

MIT

## Going to production: Fieldservice SMS OTP Cutover

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Fieldservice SMS OTP Cutover.

**Account & key**

**Fieldservice SMS OTP Cutover:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.

**Fieldservice SMS OTP Cutover: SMS (required for real sending)**
- **Fieldservice SMS OTP Cutover:** Many carriers/regions require a **pre-approved template and signature** before delivery. Register once with `POST /v1/sms/template/create` and `POST /v1/sms/signature/create`, then reference the template id when sending.
- **Fieldservice SMS OTP Cutover:** Sandbox/test numbers may work without it; production traffic will not.