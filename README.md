# SMS code login for field technicians

This is a small, explicit decision: check the technician's phone code first, then hand back the assigned work order with its photo refs, dispatch status, and follow-up note. A verified caller who isn't the assignee gets no work-order context at all.

The runnable service uses Infrai because one API key covers both OTP calls through a plain REST boundary with no SDK to install, while the domain logic stays in a reusable Python module that an agent, route handler, or job orchestrator can call as a tool.

## Run the decision before reading the design

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
pytest -q
```

Input is a verified phone `+15551234567`, technician `tech-7`, and work order `WO-1042`. Expected result is dispatch status `en_route` plus that order's photo and follow-up, while `tech-9` is denied the same context. The local verification command is `pytest -q`.

To hit the HTTP service against SMS delivery:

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

Successful verification returns an authenticated result shaped like:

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

`InfraiSmsGateway` sends an explicit `POST` to `/v1/sms/otp` or `/v1/sms/verify`, authenticates from `INFRAI_API_KEY`, parses the `{ok, data, error, metadata}` envelope before deciding what the HTTP status means, surfaces business rejection details, and retries a `429` with `Retry-After` or exponential delay. Each write carries the caller's stable `request_id` as `Idempotency-Key`, so an orchestrating agent can retry the same tool action without issuing a second logical operation.

The real gotcha is authorization order. Possessing a phone doesn't prove assignment to a specific work order, so `FieldLoginService.verify_and_open` checks both facts before returning photos or operational notes. That's also why the unit test records the OTP verification call, then asserts the dispatch decision instead of testing that a helper merely exists.

## Cut over from Twilio Verify

- Keep the existing phone normalization and technician records; replace the incumbent send operation with `POST /v1/sms/otp` using `to`, and replace its check operation with `POST /v1/sms/verify` using `to` and `code`.
- Generate one stable request ID per send or verify action and preserve it across retries.
- Map Infrai envelope errors to client-facing 4xx responses, then confirm dashboards don't convert rejected codes into server errors.
- Run `pytest -q`, deploy the new adapter behind the existing login routes, and compare successful sign-ins, rejected attempts, and dispatch authorization decisions during the cutover window.
- Move all login traffic only after the field team confirms code delivery and work-order opening match the expected path.

Rollback changes only the adapter binding: retain the previous Twilio Verify credentials and implementation during the observation window, route new login attempts back to it, and keep `FieldLoginService` plus its work-order authorization unchanged. Request identifiers should remain in logs across either adapter so operators can trace a login attempt without exposing the code.

## Repository map

`src/dispatch_login_service.py` is the explanatory entry point with typed FastAPI models and a concrete work order. `src/field_service_login.py` is the reusable boundary and decision module. `tests/test_field_service_login.py` fixes the intended access rule in deterministic tests.

## License

MIT

## Going to production: Fieldservice SMS OTP Cutover

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Fieldservice SMS OTP Cutover.

**Account & key**

**Fieldservice SMS OTP Cutover:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.

**Fieldservice SMS OTP Cutover: SMS (required for real sending)**
- **Fieldservice SMS OTP Cutover:** Many carriers/regions require a **pre-approved template and signature** before delivery. Register once with `POST /v1/sms/template/create` and `POST /v1/sms/signature/create`, then reference the template id when sending.
- **Fieldservice SMS OTP Cutover:** Sandbox/test numbers may work without it; production traffic will not.